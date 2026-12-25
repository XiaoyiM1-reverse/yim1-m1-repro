#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The camera's processor, one RAM behind its three views, the real kernel with real context switches and a virtual clock.

Python replaces only what a processor mode change needs: the switch code 4E18 / 4DF4 / interrupt return (same frames on the
same stacks as the official code, notes below), the two cache/protection set-up functions, and the timer hardware."""
import heapq
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "tools")]
from armemu import Emu, EmuError, Stop, MAGIC_RET, PAGE, PMASK, M32          # noqa: E402

READY, CUR, NODISP, NEST = 0xC15BC200, 0xC15BC210, 0xC15BC20C, 0xC14DE42C    # kernel variables
TASKMODE = 0xC15CB6D8
TCB0 = 0xC15BC2B0
IRQ_STACK = 0xF00C0000
IPUS = 150                                                                   # instructions per microsecond of virtual time


def low_memory():
    """vectors and .itcm: raw at the start of the official MAIN record"""
    import m1codec as mc
    with open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb") as f:
        raw = f.read()
    return bytes(mc.Firmware(raw).rec("MAIN").body[:0x2000])


def tcb(i):
    return TCB0 + 0x74 * i


class Core(Emu):
    def __init__(self, image=None):
        super().__init__(image)
        self.max_insn = 1 << 60
        self.irq_off = True
        self.in_irq = False
        self.us0, self.ic0 = 0.0, 0
        self.events = []                              # (time in us, number, function)
        self.nev = 0
        self.next_tick = None                         # time of the next 1 ms tick, None = timer not started
        self.sec = None                               # start of the current second of timer 5
        self.sec_pending = False
        self.due = 0                                  # icount at which something has to be looked at
        self.switches = 0
        self.names = {}                               # TCB -> text
        self.idle_us = 0.0
        self.on_switch = None
        self.stackmin = {}                            # TCB -> lowest stack pointer seen at a switch
        self.hooks[0x24C8] = self.hooks[0x2420] = lambda m: True              # caches and protection unit
        for a in (0x2C9C, 0x2CE8, 0x2D40):
            self.hooks[a] = lambda m: True                                    # cache maintenance
        self.hooks[0x4E18] = Core._dispatch
        self.hooks[0x4DF4] = Core._force_dispatch
        self.hooks[0x15C] = Core._idle                                        # wait for interrupt (standby)
        self.hooks[0x80] = Core._udelay                                       # busy wait: the clock jumps
        self.load(0, low_memory())

    # ------------------------------------------------------------ memory: one RAM of 512 MB behind 0, 4.., C..
    def _page(self, p):
        g = self.pages.get(p)
        if g is None:
            q = p & 0x1FFFF if (p >> 17) in (0, 2, 6) else p
            g = self.pages.get(q)
            if g is None:
                g = self.pages[q] = bytearray(1 << PAGE)
            self.pages[p] = g
        return g

    # ------------------------------------------------------------ status register: only the interrupt mask matters
    def _misc(self, w, pc):
        r = self.r
        op1 = w >> 21 & 3
        op2 = w >> 4 & 0xF
        if w >> 25 & 1:                                                       # MSR immediate
            if op1 == 1 and w >> 16 & 1:
                v = w & 0xFF

                def msri():
                    self.set_mask(v)
                return msri
            return lambda: None
        if op2 == 0:
            rd, rm = w >> 12 & 0xF, w & 0xF
            if op1 & 1:
                fl, ctl, spsr = w >> 19 & 1, w >> 16 & 1, op1 >> 1

                def msr():
                    x = r[rm]
                    if spsr:
                        raise EmuError("spsr write at %#x" % pc)
                    if fl:
                        self.n, self.z, self.c, self.v = x >> 31 & 1, x >> 30 & 1, x >> 29 & 1, x >> 28 & 1
                    if ctl:
                        self.set_mask(x)
                return msr

            def mrs():
                r[rd] = self.cpsr()
            return mrs
        return super()._misc(w, pc)

    def cpsr(self):
        return self.n << 31 | self.z << 30 | self.c << 29 | self.v << 28 | (0xC0 if self.irq_off else 0) | 0x13

    def set_mask(self, v):
        off = bool(v & 0x80)
        if self.irq_off and not off:
            self.due = 0                                                      # look at once
        self.irq_off = off

    # ------------------------------------------------------------ time
    def now(self):
        return self.us0 + (self.icount - self.ic0) / IPUS

    def at(self, us, fn):
        """call fn(self) at that time (in interrupt context)"""
        self.nev += 1
        heapq.heappush(self.events, (us, self.nev, fn))
        self.due = 0

    def after(self, ms, fn):
        self.at(self.now() + ms * 1000, fn)

    def _next(self):
        t = [x for x in (self.next_tick, None if self.sec is None else self.sec + 1e6) if x is not None]
        if self.events:
            t.append(self.events[0][0])
        return min(t) if t else None

    def service(self):
        """deliver what is due; called between two instructions, returns nothing"""
        while not self.irq_off and not self.in_irq:
            now = self.now()
            if self.sec is not None and self.sec + 1e6 <= now:
                self.sec += 1e6
                self.sec_pending = True
            if self.sec_pending:
                self.sec_pending = False
                self.irq(self.r32(0xC14DE430 + 0x14 + 4 * 5))
            elif self.next_tick is not None and self.next_tick <= now:
                self.next_tick += 1000
                self.irq(self.r32(0xC14DE430 + 0x14))
            elif self.events and self.events[0][0] <= now:
                fn = heapq.heappop(self.events)[2]
                self.irq(fn)
            else:
                break
        n = self._next()
        if n is None:
            self.due = self.icount + 1_000_000
        else:
            self.due = self.icount + max(1, int((n - self.now()) * IPUS) + 1)

    def irq(self, fn, *args):
        """run a handler (address or Python function) like an interrupt, then switch tasks if the kernel wants it"""
        r = self.r
        keep = r[:], self.n, self.z, self.c, self.v, self.t
        self.in_irq = self.irq_off = True
        self.w32(NEST, self.r32(NEST) + 1)
        if callable(fn):
            r[13] = IRQ_STACK                                                 # firmware functions called by it use the interrupt stack
            fn(self)
        else:
            self.sub(fn, *args, sp=IRQ_STACK)
        self.w32(NEST, self.r32(NEST) - 1)
        r[:], self.n, self.z, self.c, self.v, self.t = keep[0], *keep[1:]
        self.in_irq = self.irq_off = False
        if not self.r32(NODISP) and not self.r32(NEST) and self.r32(CUR) != self.r32(READY) and self.r32(CUR):
            self.save(r[15])
            self.load_task()

    def sub(self, fn, *args, sp=None):
        """nested call of a firmware function, no interrupts in between; registers are the caller's business"""
        r = self.r
        for i in range(4):
            r[i] = args[i] & M32 if i < len(args) else 0
        if sp is not None:
            r[13] = sp
        r[14] = MAGIC_RET
        self.t = fn & 1
        r[15] = fn & ~1
        self.go(nested=True)
        return r[0]

    # ------------------------------------------------------------ context switch, frames as the code at 4E18..4EC0
    def push(self, *v):
        r = self.r
        r[13] = (r[13] - 4 * len(v)) & M32
        for i, x in enumerate(v):
            self.w32(r[13] + 4 * i, x)

    def save(self, pc):
        r = self.r
        cur = self.r32(CUR)
        psr = self.n << 31 | self.z << 30 | self.c << 29 | self.v << 28 | self.t << 5 | 0x13
        self.push(r[12], pc)
        self.push(psr)
        self.push(r[14])
        self.push(*r[:12], self.r32(TASKMODE), 0, 0)
        self.w32(cur + 0x70, r[13])
        if r[13] < self.stackmin.get(cur, M32):
            self.stackmin[cur] = r[13]
        self.w32(CUR, 0)

    def load_task(self):
        r = self.r
        t = self.r32(READY)
        if not t:
            raise EmuError("no task is ready")
        self.w32(CUR, t)
        self.w32(NODISP, 0)
        sp = self.r32(t + 0x70)
        for i in range(13):
            r[i] = self.r32(sp + 4 * i)
        self.w32(TASKMODE, r[12])
        sp += 0x3C
        r[14] = self.r32(sp)
        psr = self.r32(sp + 4)
        r[12] = self.r32(sp + 8)
        pc = self.r32(sp + 12)
        r[13] = sp + 16
        self.n, self.z, self.c, self.v = psr >> 31 & 1, psr >> 30 & 1, psr >> 29 & 1, psr >> 28 & 1
        self.irq_off = bool(psr & 0x80)
        self.t = psr >> 5 & 1 or pc & 1
        r[15] = pc & ~1
        self.switches += 1
        self.due = 0
        if self.on_switch:
            self.on_switch(self, t)

    def _dispatch(self):
        """4E18, called inside the kernel by a running task"""
        if self.r32(NODISP) or self.in_irq:
            raise EmuError("dispatcher called where it is not allowed")
        self.save(self.r[14])
        self.load_task()
        return False                                                          # r15 is set: the main loop goes on there

    def _force_dispatch(self):
        """4DF4, start of the first task and end of a task: nothing to save"""
        self.w32(CUR, 0)
        self.load_task()
        return False

    def _udelay(self):
        self.us0 += self.r[0]
        self.due = min(self.due, self.icount)
        return True

    def _idle(self):
        """standby in the idle task: nothing happens until the next interrupt"""
        n = self._next()
        if n is None:
            raise EmuError("idle for ever")
        now = self.now()
        if n > now:
            self.idle_us += n - now
            self.us0, self.ic0 = n, self.icount
        self.irq_wake = True
        return True

    # ------------------------------------------------------------ main loop
    def go(self, nested=False, until=None):
        if hasattr(self, "quick") and self.quick():                           # the same loop with the processor in C: armfast.py
            return self.go_quick(nested, until)
        r = self.r
        dc = self.dcache
        hooks = self.hooks
        ch = self.code_hooks
        pages = self.pages
        while True:
            pc = r[15]
            if pc == MAGIC_RET:
                if nested:
                    return
                raise EmuError("return to nowhere")
            if not nested and self.icount >= self.due:
                if until is not None and until(self):
                    return
                self.service()
                pc = r[15]
            self.icount += 1
            self.pc = pc
            h = hooks.get(pc)
            if h is not None:
                if h(self):
                    lr = r[14]
                    self.t = lr & 1
                    r[15] = lr & ~1
                    continue
                if r[15] != pc:
                    continue
            k = ch.get(pc)
            if k is not None:
                k(self)
                if r[15] != pc:
                    continue
            if self.trace_pc is not None:
                self.trace_pc(pc)
            if self.t:
                self._thumb(pc)
                continue
            f = dc.get(pc)
            if f is None:
                pg = pages.get(pc >> PAGE)
                if pg is None:
                    pg = self._page(pc >> PAGE)
                o = pc & PMASK
                w = pg[o] | pg[o + 1] << 8 | pg[o + 2] << 16 | pg[o + 3] << 24
                if not w:
                    raise EmuError("fetch of zero at %#x (lr=%#x, task %s)" % (pc, r[14], self.who()))
                f = dc[pc] = self._decode(w, pc)
            cond, op = f
            if cond != 14 and not self._cond(cond):
                r[15] = pc + 4
                continue
            r[15] = pc + 8
            if op():
                continue
            r[15] = pc + 4

    def who(self):
        c = self.r32(CUR)
        if not c:
            return "-"
        return "%d:%s" % (self.r32(c + 8), self.names.get(c) or hex(self.r32(c + 0x14)))

    # ------------------------------------------------------------ start
    def reset(self):
        """the camera's start code from 2038; everything until the first task runs is official"""
        r = self.r
        self.irq_off = True
        self.in_irq = False
        self.next_tick = self.sec = None
        self.sec_pending = False
        self.events.clear()
        r[13], r[14], r[15], self.t = 0xC18160A0, 0, 0x2038, 0

    def start_timer(self, n):
        if n == 0:
            self.next_tick = self.now() + 1000
        elif n == 5:
            self.sec = self.now()
        self.due = 0

    # ------------------------------------------------------------ looking at tasks
    def tasks(self):
        out = []
        for i in range(1, 0x1F5):
            t = tcb(i)
            s = self.r8(t + 0x23)
            if s:
                out.append((i, self.r32(t + 0x14), s, self.r8(t + 0x20), t))
        return out

    def trace(self, t, n=8):
        """return addresses on the stack of a waiting task (only words behind a bl count)"""
        sp = self.r32(t + 0x70)
        top = self.r32(t + 0x6C)
        out = [self.r32(sp + 0x3C)]
        a = sp + 0x4C
        while a < top and len(out) < n:
            v = self.r32(a)
            if 0x2000 < v < 0x43F800 and not v & 3 or 0x91B860 <= v < 0x91F000 and not v & 3:
                w = self.r32(v - 4)
                if w >> 24 & 0xF == 0xB or w & 0x0FFFFFF0 == 0x012FFF30 or w == 0xE1A0E00F:
                    out.append(v)
            a += 4
        return out

    def ps(self, only=None):
        for i, ent, s, pr, t in self.tasks():
            if only and i not in only and ent not in only:
                continue
            free = self.stackmin.get(t, 0) - (self.r32(t + 0x6C) - self.r32(t + 0x18))
            print("  %3d %-8x prio %2d state %d wait %d stack %5d (lowest seen %d above the end) %s" % (
                i, ent, pr, s, self.r32(t + 0x2C), self.r32(t + 0x18), free, " ".join("%x" % x for x in self.trace(t)) if s != 8 else ""))
