#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Small ARMv5TE interpreter for running single firmware functions off-line.

Purpose: call a function of the YI M1 main program with chosen arguments and
see which tables it reads and which registers it writes.  Not cycle accurate,
no MMU, no interrupts.  Unknown instructions raise.

  emu = Emu()                 # maps the unpacked image, .bss = zero
  emu.trace_reads = [...]     # list of (lo, hi) ranges to log
  r0 = emu.call(0x3d613c, 1, ctx)
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m1img import Image  # noqa: E402

M32 = 0xFFFFFFFF
MAGIC_RET = 0xFFFF0000
PAGE = 12
PMASK = (1 << PAGE) - 1


class EmuError(Exception):
    pass


class Stop(Exception):
    pass


def s32(v):
    return v - 0x100000000 if v & 0x80000000 else v


class Emu:
    def __init__(self, image=None, override=None, strict=False):
        self.im = image or Image(override)
        self.pages = {}
        self.r = [0] * 16
        self.n = self.z = self.c = self.v = 0
        self.t = 0                       # thumb state
        self.icount = 0
        self.max_insn = 5_000_000
        self.hooks = {}                  # va -> fn(emu) ; return True to skip (acts like bx lr)
        self.code_hooks = {}             # va -> fn(emu) called before the insn, never skips
        self.log_r = None                # callable(addr,size,value,pc)
        self.log_w = None
        self.io_read = None              # callable(addr,size) -> value or None
        self.dcache = {}
        self.strict = strict
        self.cp15 = {}
        self.ro_guard = False
        self.trace_pc = None
        self.calls = None                # list to record (from, to, r0..r3)
        for n, base, d in self.im.segs:
            self.load(base, d)
        self.sp_top = 0xC18190A0 + 0x1000
        # give the stack its own area far away from firmware RAM
        self.stack_base = 0xF0000000
        self.r[13] = self.stack_base + 0x80000
        self.heap = 0xF1000000

    # -------------------------------------------------------------- memory
    def load(self, base, d):
        i = 0
        n = len(d)
        while i < n:
            a = base + i
            pg = self._page(a >> PAGE)
            o = a & PMASK
            k = min(n - i, (1 << PAGE) - o)
            pg[o:o + k] = d[i:i + k]
            i += k

    def _page(self, p):
        g = self.pages.get(p)
        if g is None:
            g = self.pages[p] = bytearray(1 << PAGE)
        return g

    def alloc(self, n, fill=0):
        a = self.heap
        self.heap += (n + 0xFF) & ~0xFF
        if fill:
            self.write_bytes(a, bytes([fill]) * n)
        return a

    def read_bytes(self, a, n):
        out = bytearray()
        while n:
            pg = self._page(a >> PAGE)
            o = a & PMASK
            k = min(n, (1 << PAGE) - o)
            out += pg[o:o + k]
            a += k
            n -= k
        return bytes(out)

    def write_bytes(self, a, d):
        self.load(a, d)
        self._inval(a, len(d))

    def _inval(self, a, n):
        pass

    def is_io(self, a):
        h = a >> 28
        return h in (2, 3) and a < 0x40000000

    def rd(self, a, sz):
        a &= M32
        if self.io_read is not None and self.is_io(a):
            v = self.io_read(a, sz)
            if v is not None:
                if self.log_r:
                    self.log_r(a, sz, v, self.pc)
                return v
        pg = self.pages.get(a >> PAGE)
        if pg is None:
            pg = self._page(a >> PAGE)
        o = a & PMASK
        if sz == 4:
            o &= ~3
            v = pg[o] | pg[o + 1] << 8 | pg[o + 2] << 16 | pg[o + 3] << 24
        elif sz == 1:
            v = pg[o]
        else:
            o &= ~1
            v = pg[o] | pg[o + 1] << 8
        if self.log_r:
            self.log_r(a, sz, v, self.pc)
        return v

    def wr(self, a, sz, v):
        a &= M32
        if self.log_w:
            self.log_w(a, sz, v & ((1 << 8 * sz) - 1), self.pc)
        if self.ro_guard and (a < 0x9B0000):
            raise EmuError("write to code/rodata %#x from %#x" % (a, self.pc))
        pg = self.pages.get(a >> PAGE)
        if pg is None:
            pg = self._page(a >> PAGE)
        o = a & PMASK
        if sz == 4:
            o &= ~3
            pg[o] = v & 0xFF
            pg[o + 1] = v >> 8 & 0xFF
            pg[o + 2] = v >> 16 & 0xFF
            pg[o + 3] = v >> 24 & 0xFF
        elif sz == 1:
            pg[o] = v & 0xFF
        else:
            o &= ~1
            pg[o] = v & 0xFF
            pg[o + 1] = v >> 8 & 0xFF

    def r8(self, a):
        return self.rd(a, 1)

    def r16(self, a):
        return self.rd(a, 2)

    def r32(self, a):
        return self.rd(a, 4)

    def w8(self, a, v):
        self.wr(a, 1, v)

    def w16(self, a, v):
        self.wr(a, 2, v)

    def w32(self, a, v):
        self.wr(a, 4, v)

    # ----------------------------------------------------------------- run
    def call(self, fn, *args, max_insn=None, sp=None):
        r = self.r
        if sp is None:
            sp = self.stack_base + 0x80000
        r[13] = sp
        extra = args[4:]
        for i, a in enumerate(extra):
            self.wr(sp + 4 * i, 4, a & M32)
        for i in range(4):
            r[i] = args[i] & M32 if i < len(args) else 0
        r[14] = MAGIC_RET
        self.t = fn & 1
        r[15] = fn & ~1
        self.run(max_insn)
        return r[0]

    def run(self, max_insn=None):
        lim = self.icount + (max_insn or self.max_insn)
        r = self.r
        dc = self.dcache
        hooks = self.hooks
        ch = self.code_hooks
        while True:
            pc = r[15]
            if pc == MAGIC_RET:
                return
            if self.icount >= lim:
                raise EmuError("instruction limit at pc=%#x" % pc)
            self.icount += 1
            self.pc = pc
            if self.trace_pc is not None:
                self.trace_pc(pc)
            h = hooks.get(pc)
            if h is not None:
                if h(self):
                    lr = r[14]
                    self.t = lr & 1
                    r[15] = lr & ~1
                    continue
            if ch:
                k = ch.get(pc)
                if k is not None:
                    k(self)
                    if r[15] != pc:
                        continue
            if self.t:
                self._thumb(pc)
                continue
            f = dc.get(pc)
            if f is None:
                pg = self.pages.get(pc >> PAGE)
                if pg is None:
                    raise EmuError("fetch from unmapped %#x (lr=%#x)" % (pc, r[14]))
                o = pc & PMASK
                w = pg[o] | pg[o + 1] << 8 | pg[o + 2] << 16 | pg[o + 3] << 24
                f = dc[pc] = self._decode(w, pc)
            cond, op = f
            if cond != 14 and not self._cond(cond):
                r[15] = pc + 4
                continue
            r[15] = pc + 8
            if op():
                continue            # op changed the pc itself
            r[15] = pc + 4

    def _cond(self, c):
        n, z, cc, v = self.n, self.z, self.c, self.v
        if c == 0:
            return z
        if c == 1:
            return not z
        if c == 2:
            return cc
        if c == 3:
            return not cc
        if c == 4:
            return n
        if c == 5:
            return not n
        if c == 6:
            return v
        if c == 7:
            return not v
        if c == 8:
            return cc and not z
        if c == 9:
            return (not cc) or z
        if c == 10:
            return n == v
        if c == 11:
            return n != v
        if c == 12:
            return (not z) and n == v
        if c == 13:
            return z or n != v
        return True

    # ------------------------------------------------------------- helpers
    def _nz(self, v):
        self.n = v >> 31 & 1
        self.z = 1 if v == 0 else 0

    def _add(self, a, b, cin, setf):
        t = a + b + cin
        res = t & M32
        if setf:
            self.n = res >> 31
            self.z = 1 if res == 0 else 0
            self.c = 1 if t > M32 else 0
            self.v = (~(a ^ b) & (a ^ res)) >> 31 & 1
        return res

    def _shift(self, ty, v, amt, cin, imm):
        """returns (value, carry); amt already masked to 0..255"""
        if ty == 0:
            if amt == 0:
                return v, cin
            if amt < 32:
                return (v << amt) & M32, v >> (32 - amt) & 1
            if amt == 32:
                return 0, v & 1
            return 0, 0
        if ty == 1:
            if amt == 0:
                if imm:
                    return 0, v >> 31
                return v, cin
            if amt < 32:
                return v >> amt, v >> (amt - 1) & 1
            if amt == 32:
                return 0, v >> 31
            return 0, 0
        if ty == 2:
            if amt == 0:
                if imm:
                    amt = 32
                else:
                    return v, cin
            if amt >= 32:
                s = v >> 31
                return (M32 if s else 0), s
            return (s32(v) >> amt) & M32, v >> (amt - 1) & 1
        if amt == 0:
            if imm:                                     # RRX
                return (cin << 31 | v >> 1) & M32, v & 1
            return v, cin
        amt &= 31
        if amt == 0:
            return v, v >> 31
        x = ((v >> amt) | (v << (32 - amt))) & M32
        return x, x >> 31

    def _jump(self, v):
        """interworking branch"""
        self.t = v & 1
        self.r[15] = v & (~1 if v & 1 else ~3) & M32

    # -------------------------------------------------------------- decode
    def _decode(self, w, pc):
        cond = w >> 28
        r = self.r
        if cond == 15:
            if (w >> 25 & 7) == 5:                      # BLX imm
                off = w & 0xFFFFFF
                if off & 0x800000:
                    off -= 0x1000000
                tgt = (pc + 8 + off * 4 + (w >> 24 & 1) * 2) & M32

                def blxi():
                    r[14] = pc + 4
                    self.t = 1
                    r[15] = tgt
                    return True
                return 14, blxi
            if (w & 0xFD70F000) == 0xF550F000:           # PLD
                return 14, lambda: None
            raise EmuError("undefined uncond %08x at %#x" % (w, pc))
        top = w >> 25 & 7
        if top == 5:
            off = w & 0xFFFFFF
            if off & 0x800000:
                off -= 0x1000000
            tgt = (pc + 8 + off * 4) & M32
            if w >> 24 & 1:
                def bl():
                    r[14] = pc + 4
                    r[15] = tgt
                    if self.calls is not None:
                        self.calls.append((pc, tgt, r[0], r[1], r[2], r[3]))
                    return True
                return cond, bl

            def b():
                r[15] = tgt
                if self.calls is not None and not (pc - 0x2000 < tgt < pc + 0x2000):
                    self.calls.append((pc, tgt, r[0], r[1], r[2], r[3]))
                return True
            return cond, b
        if top == 4:
            return cond, self._ldm(w, pc)
        if top in (2, 3):
            if top == 3 and w >> 4 & 1:
                raise EmuError("undefined %08x at %#x" % (w, pc))
            return cond, self._ldr(w, pc)
        if top in (0, 1):
            if top == 0 and (w & 0x90) == 0x90:
                return cond, self._extra(w, pc)
            if (w & 0x01900000) == 0x01000000:           # misc (no S)
                return cond, self._misc(w, pc)
            return cond, self._dp(w, pc)
        if top == 7:
            if w >> 24 & 1:
                def swi():
                    raise EmuError("swi %#x at %#x" % (w & 0xFFFFFF, pc))
                return cond, swi
            cp = w >> 8 & 0xF
            rd = w >> 12 & 0xF
            key = (cp, w >> 16 & 0xF, w & 0xF, w >> 5 & 7, w >> 21 & 7)
            if w >> 20 & 1:
                def mrc():
                    v = self.cp15.get(key, 0)
                    if rd == 15:
                        self.n, self.z, self.c, self.v = 0, 1, 0, 0
                    else:
                        r[rd] = v
                return cond, mrc

            def mcr():
                self.cp15[key] = r[rd]
            return cond, mcr
        raise EmuError("unhandled %08x at %#x" % (w, pc))

    def _dp(self, w, pc):
        r = self.r
        op = w >> 21 & 0xF
        s = w >> 20 & 1
        rn = w >> 16 & 0xF
        rd = w >> 12 & 0xF
        if w >> 25 & 1:
            rot = (w >> 8 & 0xF) * 2
            imm = w & 0xFF
            val = ((imm >> rot) | (imm << (32 - rot))) & M32 if rot else imm
            cimm = val >> 31 if rot else None

            def op2():
                return val, (self.c if cimm is None else cimm)
        else:
            rm = w & 0xF
            ty = w >> 5 & 3
            if w >> 4 & 1:
                rs = w >> 8 & 0xF

                def op2():
                    v = r[rm] + (4 if rm == 15 else 0)
                    return self._shift(ty, v & M32, r[rs] & 0xFF, self.c, False)
            else:
                amt = w >> 7 & 31
                if ty == 0 and amt == 0:
                    def op2():
                        return r[rm], self.c
                else:
                    def op2():
                        return self._shift(ty, r[rm], amt, self.c, True)

        def fin(res):
            if rd == 15:
                if s:
                    raise EmuError("exception return at %#x" % pc)
                r[15] = res & ~3
                return True
            r[rd] = res
            return None

        add = self._add
        if op == 13:                                      # MOV
            def f():
                v, c = op2()
                if s and rd != 15:
                    self._nz(v)
                    self.c = c
                return fin(v)
        elif op == 4:                                     # ADD
            def f():
                v, _ = op2()
                return fin(add(r[rn], v, 0, s and rd != 15))
        elif op == 2:                                     # SUB
            def f():
                v, _ = op2()
                return fin(add(r[rn], ~v & M32, 1, s and rd != 15))
        elif op == 10:                                    # CMP
            def f():
                v, _ = op2()
                add(r[rn], ~v & M32, 1, 1)
        elif op == 0:
            def f():
                v, c = op2()
                x = r[rn] & v
                if s:
                    self._nz(x)
                    self.c = c
                return fin(x)
        elif op == 1:
            def f():
                v, c = op2()
                x = r[rn] ^ v
                if s:
                    self._nz(x)
                    self.c = c
                return fin(x)
        elif op == 3:                                     # RSB
            def f():
                v, _ = op2()
                return fin(add(v, ~r[rn] & M32, 1, s))
        elif op == 5:                                     # ADC
            def f():
                v, _ = op2()
                return fin(add(r[rn], v, self.c, s))
        elif op == 6:                                     # SBC
            def f():
                v, _ = op2()
                return fin(add(r[rn], ~v & M32, self.c, s))
        elif op == 7:                                     # RSC
            def f():
                v, _ = op2()
                return fin(add(v, ~r[rn] & M32, self.c, s))
        elif op == 8:                                     # TST
            def f():
                v, c = op2()
                self._nz(r[rn] & v)
                self.c = c
        elif op == 9:                                     # TEQ
            def f():
                v, c = op2()
                self._nz(r[rn] ^ v)
                self.c = c
        elif op == 11:                                    # CMN
            def f():
                v, _ = op2()
                add(r[rn], v, 0, 1)
        elif op == 12:                                    # ORR
            def f():
                v, c = op2()
                x = r[rn] | v
                if s:
                    self._nz(x)
                    self.c = c
                return fin(x)
        elif op == 14:                                    # BIC
            def f():
                v, c = op2()
                x = r[rn] & ~v & M32
                if s:
                    self._nz(x)
                    self.c = c
                return fin(x)
        else:                                             # MVN
            def f():
                v, c = op2()
                x = ~v & M32
                if s:
                    self._nz(x)
                    self.c = c
                return fin(x)
        return f

    def _misc(self, w, pc):
        r = self.r
        op1 = w >> 21 & 3
        op2 = w >> 4 & 0xF
        rm = w & 0xF
        rd = w >> 12 & 0xF
        rn = w >> 16 & 0xF
        rs = w >> 8 & 0xF
        if w >> 25 & 1:                                   # MSR imm
            return lambda: None
        if op2 == 0:
            if op1 & 1:                                   # MSR reg
                fl = w >> 19 & 1

                def msr():
                    if fl:
                        x = r[rm]
                        self.n, self.z, self.c, self.v = x >> 31 & 1, x >> 30 & 1, x >> 29 & 1, x >> 28 & 1
                return msr

            def mrs():
                r[rd] = self.n << 31 | self.z << 30 | self.c << 29 | self.v << 28 | 0x1F
            return mrs
        if op2 == 1 and op1 == 1:                         # BX
            def bx():
                self._jump(r[rm])
                return True
            return bx
        if op2 == 3 and op1 == 1:                         # BLX reg
            def blx():
                t = r[rm]
                r[14] = pc + 4
                if self.calls is not None:
                    self.calls.append((pc, t, r[0], r[1], r[2], r[3]))
                self._jump(t)
                return True
            return blx
        if op2 == 1 and op1 == 3:                         # CLZ
            def clz():
                r[rd] = 32 - r[rm].bit_length()
            return clz
        if op2 == 5:                                      # QADD family
            def q():
                a, b = s32(r[rm]), s32(r[rn])
                if op1 & 2:
                    b = max(-0x80000000, min(0x7FFFFFFF, 2 * b))
                x = a - b if op1 & 1 else a + b
                r[rd] = max(-0x80000000, min(0x7FFFFFFF, x)) & M32
            return q
        if op2 & 9 == 8:                                  # SMULxy etc
            x = w >> 5 & 1
            y = w >> 6 & 1

            def h(v, t):
                v = v >> 16 if t else v & 0xFFFF
                return v - 0x10000 if v & 0x8000 else v

            def sm():
                if op1 == 0:
                    r[rn] = (h(r[rm], x) * h(r[rs], y) + s32(r[rd])) & M32
                elif op1 == 1:
                    p = (s32(r[rm]) * h(r[rs], y)) >> 16
                    r[rn] = (p + (0 if x else s32(r[rd]))) & M32
                elif op1 == 2:
                    acc = r[rn] << 32 | r[rd]
                    acc = (acc + h(r[rm], x) * h(r[rs], y)) & 0xFFFFFFFFFFFFFFFF
                    r[rd] = acc & M32
                    r[rn] = acc >> 32
                else:
                    r[rn] = (h(r[rm], x) * h(r[rs], y)) & M32
            return sm
        raise EmuError("misc %08x at %#x" % (w, pc))

    def _extra(self, w, pc):
        r = self.r
        sh = w >> 5 & 3
        rd = w >> 12 & 0xF
        rn = w >> 16 & 0xF
        rm = w & 0xF
        rs = w >> 8 & 0xF
        if sh == 0:
            if (w >> 24 & 1) == 0:
                if (w >> 23 & 1) == 0:                    # MUL/MLA
                    acc = w >> 21 & 1
                    s = w >> 20 & 1

                    def mul():
                        x = r[rm] * r[rs]
                        if acc:
                            x += r[rd]
                        x &= M32
                        r[rn] = x
                        if s:
                            self._nz(x)
                    return mul
                sg = w >> 22 & 1
                acc = w >> 21 & 1
                s = w >> 20 & 1

                def mull():
                    x = s32(r[rm]) * s32(r[rs]) if sg else r[rm] * r[rs]
                    if acc:
                        x += r[rn] << 32 | r[rd]
                    x &= 0xFFFFFFFFFFFFFFFF
                    r[rd] = x & M32
                    r[rn] = x >> 32
                    if s:
                        self.n = x >> 63
                        self.z = 1 if x == 0 else 0
                return mull
            b = w >> 22 & 1                               # SWP

            def swp():
                a = r[rn]
                v = r[rm]
                sz = 1 if b else 4
                o = self.rd(a, sz)
                self.wr(a, sz, v)
                r[rd] = o
            return swp
        P, U, I, W, L = w >> 24 & 1, w >> 23 & 1, w >> 22 & 1, w >> 21 & 1, w >> 20 & 1
        imm = (w >> 4 & 0xF0) | w & 0xF

        def f():
            base = r[rn]
            off = imm if I else r[rm]
            ea = (base + off if U else base - off) & M32
            a = ea if P else base
            if (not P) or W:
                wb = True
            else:
                wb = False
            if L:
                if sh == 1:
                    v = self.rd(a, 2)
                elif sh == 2:
                    v = self.rd(a, 1)
                    if v & 0x80:
                        v |= 0xFFFFFF00
                else:
                    v = self.rd(a, 2)
                    if v & 0x8000:
                        v |= 0xFFFF0000
                if wb:
                    r[rn] = ea
                r[rd] = v
                if rd == 15:
                    raise EmuError("ldrh pc")
            else:
                if sh == 1:
                    self.wr(a, 2, r[rd])
                    if wb:
                        r[rn] = ea
                elif sh == 2:                              # LDRD
                    v0 = self.rd(a, 4)
                    v1 = self.rd(a + 4, 4)
                    if wb:
                        r[rn] = ea
                    r[rd] = v0
                    r[rd + 1] = v1
                else:                                      # STRD
                    self.wr(a, 4, r[rd])
                    self.wr(a + 4, 4, r[rd + 1])
                    if wb:
                        r[rn] = ea
        return f

    def _ldr(self, w, pc):
        r = self.r
        P, U, B, W, L = w >> 24 & 1, w >> 23 & 1, w >> 22 & 1, w >> 21 & 1, w >> 20 & 1
        rn = w >> 16 & 0xF
        rd = w >> 12 & 0xF
        reg = w >> 25 & 1
        imm = w & 0xFFF
        rm = w & 0xF
        ty = w >> 5 & 3
        amt = w >> 7 & 31
        sz = 1 if B else 4

        def f():
            base = r[rn]
            if rn == 15:
                base &= ~3
            off = self._shift(ty, r[rm], amt, self.c, True)[0] if reg else imm
            ea = (base + off if U else base - off) & M32
            a = ea if P else base
            if L:
                v = self.rd(a, sz)
                if sz == 4 and a & 3:
                    k = (a & 3) * 8
                    v = ((v >> k) | (v << (32 - k))) & M32
                if (not P) or W:
                    r[rn] = ea
                if rd == 15:
                    if self.calls is not None:
                        self.calls.append((pc, v, r[0], r[1], r[2], r[3]))
                    self._jump(v)
                    return True
                r[rd] = v
            else:
                v = r[rd] + (4 if rd == 15 else 0)
                self.wr(a, sz, v)
                if (not P) or W:
                    r[rn] = ea
            return None
        return f

    def _ldm(self, w, pc):
        r = self.r
        P, U, S, W, L = w >> 24 & 1, w >> 23 & 1, w >> 22 & 1, w >> 21 & 1, w >> 20 & 1
        rn = w >> 16 & 0xF
        regs = [i for i in range(16) if w >> i & 1]
        n = len(regs)
        if S:
            raise EmuError("ldm^ at %#x" % pc)

        def f():
            base = r[rn]
            if U:
                a = base + (4 if P else 0)
                nb = base + 4 * n
            else:
                a = base - 4 * n + (0 if P else 4)
                nb = base - 4 * n
            a &= M32
            if L:
                vals = [self.rd(a + 4 * i, 4) for i in range(n)]
                if W and rn not in regs:
                    r[rn] = nb & M32
                j = None
                for i, x in enumerate(regs):
                    if x == 15:
                        j = vals[i]
                    else:
                        r[x] = vals[i]
                if j is not None:
                    self._jump(j)
                    return True
            else:
                for i, x in enumerate(regs):
                    v = r[x] + (4 if x == 15 else 0)
                    self.wr(a + 4 * i, 4, v)
                if W:
                    r[rn] = nb & M32
            return None
        return f

    # --------------------------------------------------------------- thumb
    def _thumb(self, pc):
        r = self.r
        h = self.rd_code16(pc)
        nxt = pc + 2
        op = h >> 13
        if op == 0:
            if (h >> 11 & 3) != 3:
                ty = h >> 11 & 3
                v, c = self._shift(ty, r[h >> 3 & 7], h >> 6 & 31, self.c, True)
                r[h & 7] = v
                self._nz(v)
                self.c = c
            else:
                b = r[h >> 6 & 7] if not h >> 10 & 1 else h >> 6 & 7
                a = r[h >> 3 & 7]
                r[h & 7] = self._add(a, ~b & M32, 1, 1) if h >> 9 & 1 else self._add(a, b, 0, 1)
        elif op == 1:
            rd = h >> 8 & 7
            i = h & 0xFF
            k = h >> 11 & 3
            if k == 0:
                r[rd] = i
                self._nz(i)
            elif k == 1:
                self._add(r[rd], ~i & M32, 1, 1)
            elif k == 2:
                r[rd] = self._add(r[rd], i, 0, 1)
            else:
                r[rd] = self._add(r[rd], ~i & M32, 1, 1)
        elif h >> 10 == 0x10:
            k = h >> 6 & 0xF
            rd = h & 7
            m = r[h >> 3 & 7]
            a = r[rd]
            if k in (2, 3, 4, 7):
                ty = {2: 0, 3: 1, 4: 2, 7: 3}[k]
                v, c = self._shift(ty, a, m & 0xFF, self.c, False)
                self.c = c
                r[rd] = v
                self._nz(v)
            elif k == 5:
                r[rd] = self._add(a, m, self.c, 1)
            elif k == 6:
                r[rd] = self._add(a, ~m & M32, self.c, 1)
            elif k == 8:
                self._nz(a & m)
            elif k == 9:
                r[rd] = self._add(0, ~m & M32, 1, 1)
            elif k == 10:
                self._add(a, ~m & M32, 1, 1)
            elif k == 11:
                self._add(a, m, 0, 1)
            else:
                v = {0: a & m, 1: a ^ m, 12: a | m, 13: a * m, 14: a & ~m, 15: ~m}[k] & M32
                r[rd] = v
                self._nz(v)
        elif h >> 10 == 0x11:
            k = h >> 8 & 3
            rm = h >> 3 & 0xF
            rd = (h & 7) | (h >> 4 & 8)
            m = (pc + 4) if rm == 15 else r[rm]
            if k == 3:
                if h >> 7 & 1:
                    r[14] = (pc + 2) | 1
                self._jump(m)
                return
            if k == 0:
                v = ((pc + 4 if rd == 15 else r[rd]) + m) & M32
                if rd == 15:
                    r[15] = v & ~1
                    return
                r[rd] = v
            elif k == 1:
                self._add(pc + 4 if rd == 15 else r[rd], ~m & M32, 1, 1)
            else:
                if rd == 15:
                    r[15] = m & ~1
                    return
                r[rd] = m
        elif h >> 11 == 9:
            r[h >> 8 & 7] = self.rd(((pc + 4) & ~3) + (h & 0xFF) * 4, 4)
        elif h >> 12 == 5:
            a = (r[h >> 3 & 7] + r[h >> 6 & 7]) & M32
            k = h >> 9 & 7
            rd = h & 7
            if k == 0:
                self.wr(a, 4, r[rd])
            elif k == 1:
                self.wr(a, 2, r[rd])
            elif k == 2:
                self.wr(a, 1, r[rd])
            elif k == 3:
                v = self.rd(a, 1)
                r[rd] = v | 0xFFFFFF00 if v & 0x80 else v
            elif k == 4:
                r[rd] = self.rd(a, 4)
            elif k == 5:
                r[rd] = self.rd(a, 2)
            elif k == 6:
                r[rd] = self.rd(a, 1)
            else:
                v = self.rd(a, 2)
                r[rd] = v | 0xFFFF0000 if v & 0x8000 else v
        elif op == 3:
            i = h >> 6 & 31
            a = r[h >> 3 & 7]
            rd = h & 7
            if h >> 12 & 1:
                a = (a + i) & M32
                if h >> 11 & 1:
                    r[rd] = self.rd(a, 1)
                else:
                    self.wr(a, 1, r[rd])
            else:
                a = (a + i * 4) & M32
                if h >> 11 & 1:
                    r[rd] = self.rd(a, 4)
                else:
                    self.wr(a, 4, r[rd])
        elif h >> 12 == 8:
            a = (r[h >> 3 & 7] + (h >> 6 & 31) * 2) & M32
            if h >> 11 & 1:
                r[h & 7] = self.rd(a, 2)
            else:
                self.wr(a, 2, r[h & 7])
        elif h >> 12 == 9:
            a = (r[13] + (h & 0xFF) * 4) & M32
            if h >> 11 & 1:
                r[h >> 8 & 7] = self.rd(a, 4)
            else:
                self.wr(a, 4, r[h >> 8 & 7])
        elif h >> 12 == 10:
            r[h >> 8 & 7] = ((r[13] if h >> 11 & 1 else (pc + 4) & ~3) + (h & 0xFF) * 4) & M32
        elif h >> 8 == 0xB0:
            i = (h & 0x7F) * 4
            r[13] = (r[13] - i if h >> 7 & 1 else r[13] + i) & M32
        elif h >> 9 == 0x5A:                              # push
            regs = [i for i in range(8) if h >> i & 1] + ([14] if h >> 8 & 1 else [])
            a = r[13] - 4 * len(regs)
            r[13] = a
            for i, x in enumerate(regs):
                self.wr(a + 4 * i, 4, r[x])
        elif h >> 9 == 0x5E:                              # pop
            regs = [i for i in range(8) if h >> i & 1]
            a = r[13]
            for x in regs:
                r[x] = self.rd(a, 4)
                a += 4
            if h >> 8 & 1:
                v = self.rd(a, 4)
                r[13] = a + 4
                self._jump(v)
                return
            r[13] = a
        elif h >> 12 == 12:
            rn = h >> 8 & 7
            regs = [i for i in range(8) if h >> i & 1]
            a = r[rn]
            if h >> 11 & 1:
                for x in regs:
                    r[x] = self.rd(a, 4)
                    a += 4
                if rn not in regs:
                    r[rn] = a & M32
            else:
                for x in regs:
                    self.wr(a, 4, r[x])
                    a += 4
                r[rn] = a & M32
        elif h >> 12 == 13:
            c = h >> 8 & 0xF
            if c >= 14:
                raise EmuError("thumb swi/undef %04x at %#x" % (h, pc))
            if self._cond(c):
                o = h & 0xFF
                if o & 0x80:
                    o -= 0x100
                r[15] = (pc + 4 + o * 2) & M32
                return
        elif h >> 11 == 0x1C:
            o = h & 0x7FF
            if o & 0x400:
                o -= 0x800
            r[15] = (pc + 4 + o * 2) & M32
            return
        elif h >> 11 == 0x1E:
            o = h & 0x7FF
            if o & 0x400:
                o -= 0x800
            r[14] = (pc + 4 + (o << 12)) & M32
        elif h >> 11 in (0x1F, 0x1D):
            t = (r[14] + (h & 0x7FF) * 2) & M32
            r[14] = (pc + 2) | 1
            if self.calls is not None:
                self.calls.append((pc, t, r[0], r[1], r[2], r[3]))
            if h >> 11 == 0x1D:
                self.t = 0
                r[15] = t & ~3
            else:
                r[15] = t & ~1
            return
        else:
            raise EmuError("thumb %04x at %#x" % (h, pc))
        r[15] = nxt

    def rd_code16(self, a):
        pg = self._page(a >> PAGE)
        o = a & PMASK
        return pg[o] | pg[o + 1] << 8


# ------------------------------------------------------------------ the same in C
SlowEmu = Emu
if os.environ.get("M1_SLOW") != "1":
    try:
        sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))
        import armfast
        Emu = armfast.make(Emu, EmuError, PAGE, PMASK, MAGIC_RET)
    except Exception as x:                               # no compiler: slow, but the results are the same
        print("(slow processor in Python: %s)" % x, file=sys.stderr)


# ------------------------------------------------------------------ selftest
def selftest():
    e = Emu()
    # division helpers, memcpy, strcmp-like routines of the firmware itself
    import random
    rnd = random.Random(1)
    for _ in range(300):
        v = rnd.randrange(-2**31, 2**31)
        q = int(abs(v) // 10) * (1 if v >= 0 else -1)
        assert s32(e.call(0x18E790, v)) == q, v                  # n / 10
        assert s32(e.call(0x18E7A4, v)) == v - 10 * q, v         # n % 10
    src = e.alloc(4096)
    dst = e.alloc(4096)
    for n in (0, 1, 2, 3, 4, 7, 15, 16, 31, 33, 100, 255, 1024):
        for so in (0, 1, 2, 3):
            for do in (0, 1, 3):
                d = bytes(rnd.randrange(256) for _ in range(n))
                e.write_bytes(src, bytes(4096))
                e.write_bytes(dst, b"\xAA" * 4096)
                e.write_bytes(src + so, d)
                e.call(0x18DB8C, dst + do, src + so, n)          # memcpy
                got = e.read_bytes(dst, 2048)
                assert got[do:do + n] == d and got[do + n:] == b"\xAA" * (2048 - do - n) and got[:do] == b"\xAA" * do, (n, so, do)
    # switch helper: property 0xB
    r = e.call(0x18E740, 0x6B9044 + 0x74, 0x39, 0xB)
    print("selftest ok; property 0xB ->", hex(0x15C5F4 + r))


if __name__ == "__main__":
    selftest()
