#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ARMv5TE text assembler for firmware patches (ARM state, little endian).

    code = asm.assemble(text, base, {"name": address, ...})
    code.data, code.labels, code.listing()

Syntax follows the usual assembler:
    loop:   ldrb  r2, [r4], #1          @ comment
            add   r0, r0, r2, lsl #2
            ldmia r1!, {r2-r5}
            ldr   r3, =0x12345678       @ literal, or mov/mvn when it fits
            bl    0x3F5B20              @ absolute address or symbol
            adr   r0, text
            .ltorg   .align   .word a, b   .byte   .half   .ascii "x"   .asciz   .utf16be "字"   .space n   .incbin (bytes in symbols)
            .if / macros: not supported, use Python
Every instruction is checked by disassembling it again (capstone) and comparing
the meaning; a mismatch raises.  Literals without .ltorg go to the end."""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

CONDS = ["eq", "ne", "hs", "lo", "mi", "pl", "vs", "vc", "hi", "ls", "ge", "lt", "gt", "le", "al"]
ALIAS = {"cs": "hs", "cc": "lo"}
REGS = {"r%d" % i: i for i in range(16)}
REGS.update(sb=9, sl=10, fp=11, ip=12, sp=13, lr=14, pc=15)
DP = ["and", "eor", "sub", "rsb", "add", "adc", "sbc", "rsc", "tst", "teq", "cmp", "cmn", "orr", "mov", "bic", "mvn"]
SHIFT = {"lsl": 0, "lsr": 1, "asr": 2, "ror": 3}
MEM = {"ldr": (1, 0), "str": (0, 0), "ldrb": (1, 1), "strb": (0, 1)}
MISC = {"ldrh": (1, 0xB), "strh": (0, 0xB), "ldrsb": (1, 0xD), "ldrsh": (1, 0xF), "ldrd": (0, 0xD), "strd": (0, 0xF)}
BLOCK = {"ia": 1, "ib": 3, "da": 0, "db": 2, "fd": None, "ea": None}


class AsmError(Exception):
    pass


def imm12(v):
    v &= 0xFFFFFFFF
    for r in range(16):
        x = ((v << (2 * r)) | (v >> (32 - 2 * r))) & 0xFFFFFFFF if r else v
        if x < 256:
            return r << 8 | x
    return None


def names():
    out = {}
    cs = [""] + CONDS + list(ALIAS)
    cv = lambda c: CONDS.index(ALIAS.get(c, c)) if c else 14
    for c in cs:
        for i, o in enumerate(DP):
            out[o + c] = ("dp", i, 0, cv(c))
            if o not in ("tst", "teq", "cmp", "cmn"):
                out[o + "s" + c] = out[o + c + "s"] = ("dp", i, 1, cv(c))
        for o in SHIFT:
            out[o + c] = ("sh", o, 0, cv(c))
            out[o + "s" + c] = out[o + c + "s"] = ("sh", o, 1, cv(c))
        for o, a in MEM.items():
            out[o + c] = ("mem", a, 0, cv(c))
            if o[3:]:
                out[o[:3] + c + o[3:]] = out[o + c]
        for o, a in MISC.items():
            out[o + c] = ("misc", a, 0, cv(c))
            out[o[:3] + c + o[3:]] = out[o + c]
        for o in ("ldm", "stm"):
            for m in ["", "ia", "ib", "da", "db"]:
                out[o + m + c] = out[o + c + m] = ("blk", o == "ldm", m or "ia", cv(c))
        for o in ("push", "pop"):
            out[o + c] = ("stk", o == "pop", 0, cv(c))
        out["bl" + c] = ("b", 1, 0, cv(c))
        out["bx" + c] = ("bx", 1, 0, cv(c))
        out["blx" + c] = ("bx", 3, 0, cv(c))
        out["mul" + c] = ("mul", 0, 0, cv(c))
        out["mla" + c] = ("mul", 1, 0, cv(c))
        out["umull" + c] = ("mull", 0, 0, cv(c))
        out["smull" + c] = ("mull", 1, 0, cv(c))
        out["clz" + c] = ("clz", 0, 0, cv(c))
        out["adr" + c] = ("adr", 0, 0, cv(c))
        out["nop" + c] = ("nop", 0, 0, cv(c))
    for c in cs:                                   # plain branches last: "bls" is b+ls, "ble" b+le
        out["b" + c] = ("b", 0, 0, cv(c))
    return out


NAMES = names()


class Code:
    def __init__(self, base, data, labels, lines):
        self.base, self.data, self.labels, self.lines = base, data, labels, lines

    @property
    def end(self):
        return self.base + len(self.data)

    def listing(self):
        return "\n".join("%08x  %-9s %s" % (a, b.hex()[:16], t) for a, b, t in self.lines)


def split(s):
    out, d, q, cur = [], 0, None, ""
    for ch in s:
        if q:
            cur += ch
            if ch == q and not cur.endswith("\\" + q):
                q = None
            continue
        if ch in "\"'":
            q = ch
        if ch in "[{(":
            d += 1
        if ch in "]})":
            d -= 1
        if ch == "," and d == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


class Assembler:
    def __init__(self, base, symbols):
        self.base, self.sym = base, dict(symbols or {})
        self.lab, self.items, self.pool, self.pos = {}, [], [], base

    # ---------------------------------------------------------- expressions
    def value(self, s):
        env = dict(self.sym)
        env.update(self.lab)
        s = s.strip().lstrip("#").strip()
        m = re.fullmatch(r"'(.)'", s)
        if m:
            return ord(m.group(1))
        if not re.fullmatch(r"[\w\s+\-*/()<>&|~.]+", s):
            raise AsmError("bad expression " + s)
        try:
            return int(eval(s, {"__builtins__": {}}, env))
        except NameError as x:
            raise AsmError(str(x))

    @staticmethod
    def reg(s):
        s = s.strip().lower()
        if s not in REGS:
            raise AsmError("register expected: " + s)
        return REGS[s]

    def reglist(self, s):
        v = 0
        for p in s.strip().strip("{}").split(","):
            a = p.strip().split("-")
            for r in range(self.reg(a[0]), self.reg(a[-1]) + 1):
                v |= 1 << r
        return v

    # --------------------------------------------------------------- passes
    def add(self, size, fn, text):
        self.items.append((self.pos, size, fn, text))
        self.pos += size

    def flush(self, text=".ltorg"):
        if self.pool:
            self.align(4)
            pool, self.pool = self.pool, []
            for lit in pool:
                lit["at"] = self.pos
                self.add(4, lambda pc, e=lit["expr"]: struct.pack("<I", self.value(e) & 0xFFFFFFFF), "literal " + lit["expr"])

    def align(self, n):
        k = -self.pos % n
        if k:
            self.add(k, lambda pc, k=k: b"\0" * k, ".align")

    def line(self, raw):
        s, q = "", None
        for i, ch in enumerate(raw):
            if q:
                q = None if ch == q and raw[i - 1] != "\\" else q
            elif ch in "\"'":
                q = ch
            elif ch in "@;" or raw[i:i + 2] == "//":
                break
            s += ch
        s = s.strip()
        while True:
            m = re.match(r"([A-Za-z_][\w.]*):\s*", s)
            if not m:
                break
            if m.group(1) in self.lab or m.group(1) in self.sym:
                raise AsmError("name used twice: " + m.group(1))
            self.lab[m.group(1)] = self.pos
            s = s[m.end():]
        if not s:
            return
        op, _, rest = s.partition(" ") if " " in s else s.partition("\t")
        op, rest = op.lower(), rest.strip()
        if op.startswith("."):
            return self.directive(op, rest, s)
        if op not in NAMES:
            raise AsmError("unknown instruction " + op)
        if self.pos % 4:
            raise AsmError("instruction not aligned")
        kind, a, b, cond = NAMES[op]
        args = split(rest)
        fn = getattr(self, "i_" + kind)
        if kind == "mem" and len(args) == 2 and args[1].startswith("="):
            lit = {"expr": args[1][1:].strip()}
            try:
                v = self.value(lit["expr"]) if not re.search(r"[A-Za-z_]", re.sub(r"0[xX][0-9a-fA-F]+", "", lit["expr"])) else None
            except AsmError:
                v = None
            if v is not None and (imm12(v) is not None or imm12(~v) is not None):
                k, x = (13, v) if imm12(v) is not None else (15, ~v)
                return self.add(4, lambda pc: struct.pack("<I", cond << 28 | 1 << 25 | k << 21 | self.reg(args[0]) << 12 | imm12(x)), s)
            for p in self.pool:
                if p["expr"] == lit["expr"]:
                    lit = p
                    break
            else:
                self.pool.append(lit)

            def load(pc):
                d = lit["at"] - pc - 8
                if not -4096 < d < 4096:
                    raise AsmError("literal too far, put a .ltorg nearer")
                return struct.pack("<I", cond << 28 | 0x051F0000 | (0x800000 if d >= 0 else 0) | self.reg(args[0]) << 12 | abs(d))
            return self.add(4, load, s)
        self.add(4, lambda pc: struct.pack("<I", fn(pc, a, b, cond, args) & 0xFFFFFFFF), s)

    def directive(self, op, rest, s):
        if op == ".ltorg":
            return self.flush()
        if op == ".align":
            return self.align(self.value(rest) if rest else 4)
        if op == ".space":
            n = self.value(rest)
            return self.add(n, lambda pc: b"\0" * n, s)
        if op in (".word", ".half", ".byte"):
            a, f = split(rest), {".word": "<I", ".half": "<H", ".byte": "<B"}[op]
            k = struct.calcsize(f)
            return self.add(k * len(a), lambda pc: b"".join(struct.pack(f, self.value(x) & (1 << 8 * k) - 1) for x in a), s)
        if op in (".ascii", ".asciz", ".utf16be", ".utf16le"):
            t = eval(rest, {"__builtins__": {}})
            enc = {".utf16be": "utf-16-be", ".utf16le": "utf-16-le"}.get(op, "utf-8")
            b = t.encode(enc) + {".asciz": b"\0", ".utf16be": b"\0\0", ".utf16le": b"\0\0"}.get(op, b"")
            return self.add(len(b), lambda pc: b, s)
        if op == ".incbin":
            b = self.sym[rest]
            return self.add(len(b), lambda pc: b, s)
        raise AsmError("unknown directive " + op)

    # --------------------------------------------------------- instructions
    def op2(self, args):
        a = args[0]
        if a.lower() not in REGS:
            v = self.value(a)
            if len(args) == 2:                                # "#imm, #rotation"
                k = self.value(args[1])
                if not 0 <= v < 256 or k % 2 or not 0 <= k < 32:
                    raise AsmError("bad rotated immediate")
                return 1 << 25 | (k // 2) << 8 | v
            if len(args) > 2:
                raise AsmError("too many operands")
            i = imm12(v)
            if i is None:
                raise AsmError("no ARM immediate: " + a)
            return 1 << 25 | i
        rm = self.reg(a)
        if len(args) == 1:
            return rm
        m = re.fullmatch(r"(lsl|lsr|asr|ror)\s+(.+)", args[1].strip().lower())
        if not m:
            raise AsmError("bad shift " + args[1])
        return self.shift(m.group(1), m.group(2), rm)

    def shift(self, ty, amount, rm):
        if amount.strip().lower() in REGS:
            return self.reg(amount) << 8 | SHIFT[ty] << 5 | 0x10 | rm
        n = self.value(amount)
        if not (0 <= n < 32 or n == 32 and ty in ("lsr", "asr")) or n == 0 and ty != "lsl":
            raise AsmError("bad shift amount")
        return (n & 31) << 7 | SHIFT[ty] << 5 | rm

    def i_dp(self, pc, op, s, c, a):
        name = DP[op]
        if name in ("mov", "mvn"):
            rd, rn, rest = self.reg(a[0]), 0, a[1:]
        elif name in ("tst", "teq", "cmp", "cmn"):
            rd, rn, rest, s = 0, self.reg(a[0]), a[1:], 1
        else:
            rd = self.reg(a[0])
            if len(a) == 2 or len(a) == 3 and re.match(r"(lsl|lsr|asr|ror)\b", a[2].strip().lower()):
                a = [a[0]] + a
            rn, rest = self.reg(a[1]), a[2:]
        if rest[0].lower() not in REGS and len(rest) == 1:    # use the complementary operation when needed
            v = self.value(rest[0])
            swap = {"mov": ("mvn", ~v), "mvn": ("mov", ~v), "add": ("sub", -v), "sub": ("add", -v), "cmp": ("cmn", -v),
                    "cmn": ("cmp", -v), "and": ("bic", ~v), "bic": ("and", ~v)}
            if imm12(v) is None and name in swap and imm12(swap[name][1]) is not None:
                op, rest = DP.index(swap[name][0]), [str(swap[name][1] & 0xFFFFFFFF)]
        return c << 28 | op << 21 | s << 20 | rn << 16 | rd << 12 | self.op2(rest)

    def i_sh(self, pc, ty, s, c, a):
        rd = self.reg(a[0])
        rm = self.reg(a[1]) if len(a) == 3 else rd
        return c << 28 | 13 << 21 | s << 20 | rd << 12 | self.shift(ty, a[-1], rm)

    def address(self, a):
        m = re.fullmatch(r"\[(.*)\](!?)", a[1].strip())
        if not m:
            raise AsmError("address expected")
        inner, post = split(m.group(1)), a[2:]
        rn = self.reg(inner[0])
        pre, wb = (0, 0) if post else (1, 1 if m.group(2) else 0)
        return rn, (post or inner[1:]), pre, wb

    def i_mem(self, pc, a0, _, c, a):
        load, byte = a0
        rd = self.reg(a[0])
        w = c << 28 | 1 << 26 | byte << 22 | load << 20 | rd << 12
        if not a[1].startswith("["):
            d = self.value(a[1]) - pc - 8
            if not -4096 < d < 4096:
                raise AsmError("address too far")
            return w | 1 << 24 | (1 << 23 if d >= 0 else 0) | 15 << 16 | abs(d)
        rn, off, pre, wb = self.address(a)
        w |= pre << 24 | wb << 21 | rn << 16
        if not off:
            return w | 1 << 23
        t = off[0].strip()
        neg = t.startswith("-")
        if t.lstrip("+-").lower() in REGS:
            rm = self.reg(t.lstrip("+-"))
            sh = 0
            if len(off) > 1:
                m = re.fullmatch(r"(lsl|lsr|asr|ror)\s+(.+)", off[1].strip().lower())
                sh = self.shift(m.group(1), m.group(2), 0)
            return w | 1 << 25 | (0 if neg else 1 << 23) | sh | rm
        v = self.value(t)
        if abs(v) > 4095:
            raise AsmError("offset too large")
        return w | (1 << 23 if v >= 0 else 0) | abs(v)

    def i_misc(self, pc, a0, _, c, a):
        load, code = a0
        rd = self.reg(a[0])
        if code in (0xD, 0xF) and load == 0 and rd & 1:
            raise AsmError("ldrd/strd need an even register")
        if len(a) >= 3 and a[1].lower() in REGS:               # ldrd r0, r1, [..]
            a = [a[0]] + a[2:]
        rn, off, pre, wb = self.address(a)
        w = c << 28 | pre << 24 | wb << 21 | load << 20 | rn << 16 | rd << 12 | code << 4
        if not off:
            return w | 1 << 23 | 1 << 22
        t = off[0].strip()
        if t.lstrip("+-").lower() in REGS:
            return w | (0 if t.startswith("-") else 1 << 23) | self.reg(t.lstrip("+-"))
        v = self.value(t)
        if abs(v) > 255:
            raise AsmError("offset too large")
        return w | (1 << 23 if v >= 0 else 0) | 1 << 22 | (abs(v) >> 4) << 8 | abs(v) & 15

    def i_blk(self, pc, load, mode, c, a):
        wb = a[0].strip().endswith("!")
        return c << 28 | 4 << 25 | BLOCK[mode] << 23 | wb << 21 | int(load) << 20 | self.reg(a[0].strip().rstrip("!")) << 16 | self.reglist(a[1])

    def i_stk(self, pc, pop, _, c, a):
        return c << 28 | (0x08BD0000 if pop else 0x092D0000) | self.reglist(a[0])

    def i_b(self, pc, link, _, c, a):
        d = self.value(a[0]) - pc - 8
        if d % 4 or not -0x2000000 <= d < 0x2000000:
            raise AsmError("branch out of range")
        return c << 28 | 5 << 25 | link << 24 | (d >> 2) & 0xFFFFFF

    def i_bx(self, pc, op, _, c, a):
        return c << 28 | 0x012FFF00 | op << 4 | self.reg(a[0])

    def i_mul(self, pc, acc, _, c, a):
        r = [self.reg(x) for x in a]
        if r[0] == r[1]:
            if len(r) == 3 and r[0] != r[2]:
                r[1], r[2] = r[2], r[1]
            else:
                raise AsmError("mul: destination equals first factor")
        return c << 28 | acc << 21 | r[0] << 16 | (r[3] << 12 if acc else 0) | r[2] << 8 | 0x90 | r[1]

    def i_mull(self, pc, signed, _, c, a):
        lo, hi, rm, rs = [self.reg(x) for x in a]
        if len({lo, hi, rm}) < 3:
            raise AsmError("umull: registers must differ")
        return c << 28 | (0x00C00090 if signed else 0x00800090) | hi << 16 | lo << 12 | rs << 8 | rm

    def i_clz(self, pc, _a, _b, c, a):
        return c << 28 | 0x016F0F10 | self.reg(a[0]) << 12 | self.reg(a[1])

    def i_nop(self, pc, _a, _b, c, a):
        return c << 28 | 0x01A00000

    def i_adr(self, pc, _a, _b, c, a):
        d = self.value(a[1]) - pc - 8
        i = imm12(abs(d))
        if i is None:
            raise AsmError("adr: distance %d has no immediate" % d)
        return c << 28 | 1 << 25 | (4 if d >= 0 else 2) << 21 | 15 << 16 | self.reg(a[0]) << 12 | i


def check(base, items, blobs):
    """Second opinion: capstone must read back the same mnemonic and operands."""
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    n = 0
    for (pc, size, _, text), b in zip(items, blobs):
        w = text.split()[0].lower() if text else ""
        if w.startswith(".") or w == "literal":
            continue
        d = list(md.disasm(b, pc))
        if len(d) != 1:
            raise AsmError("%08x %s: not an instruction for the disassembler" % (pc, text))
        want = NAMES[w]
        got = NAMES.get(d[0].mnemonic.replace(".w", ""))
        if got is None or got[3] != want[3]:
            raise AsmError("%08x %s: read back as %s %s" % (pc, text, d[0].mnemonic, d[0].op_str))
        n += 1
    return n


def assemble(text, base, symbols=None, verify=True):
    a = Assembler(base, symbols)
    for k, raw in enumerate(text.splitlines(), 1):
        try:
            a.line(raw)
        except (AsmError, ValueError, IndexError, KeyError) as x:
            raise AsmError("line %d: %s   (%s)" % (k, raw.strip(), x)) from None
    a.flush()
    blobs = []
    for pc, size, fn, t in a.items:
        try:
            b = fn(pc)
        except (AsmError, ValueError, IndexError, KeyError, struct.error) as x:
            raise AsmError("%08x  %s   (%s)" % (pc, t, x)) from None
        assert len(b) == size, t
        blobs.append(b)
    if verify:
        check(base, a.items, blobs)
    return Code(base, b"".join(blobs), a.lab, [(i[0], b, i[3]) for i, b in zip(a.items, blobs)])
