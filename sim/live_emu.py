#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The camera around our Live code, in the emulator.  Everything starts where the camera itself starts it: end of the half
press job 7D564, full press at 7D668, save task 121D34 (normal photos), writer 33658 (HDR).  Official: the file system on a
synthetic card, both save tasks, frame search, JPEG driver down to 2C45DC.  Models: sensor, JPEG hardware, the exposures
inside 7F144, and in place of the kernel a small scheduler that changes tasks where they wait (tests/sim_f2.py runs the real
kernel).  The whole start-up order is only as good as this list: see check_hooks()."""
import hashlib
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(ROOT)
sys.path[:0] = [HERE, os.path.join(ROOT, "tools")]
import build_f2 as B                                              # noqa: E402
import fsemu                                                      # noqa: E402
from armemu import PAGE, Emu, Stop                                # noqa: E402


class DramEmu(Emu):
    """DRAM is visible at 0, 0x40000000 and 0xC0000000."""

    def _page(self, p):
        g = self.pages.get(p)
        if g is None:
            top = p << PAGE >> 28
            c = p | 0x40000000 >> PAGE if top in (0, 1) else p - (0x80000000 >> PAGE) if top in (0xC, 0xD) else p
            g = self.pages.get(c)
            if g is None:
                g = self.pages[c] = bytearray(1 << PAGE)
            self.pages[p] = g
        return g


fsemu.Emu = DramEmu
from fs_dir import DRV, boot, path                                # noqa: E402
from fs_append import parse_exfat, parse_fat32                    # noqa: E402

RING, SLOTSZ, NSLOT, RINGEND = 0x1D203C00, 0x11800, 38, 0x1D54E400
RAW = RING + NSLOT * SLOTSZ
SAFE, STACK, STACKSZ, PLUS = 0x015D8000, 0x015D9000, 0xE00, 0x015DA000
HEAP = (0x015D7BA0, 0x016D7BA0)
TCB, ID = 0xC15BC2B0, 55
UI = 0xC1401074
PIPE, HDRQ = 0xC1513908, 0xC14098A0                               # pictures not yet written: normal way, HDR way
MARK = 0x564C314D
FIELDS = "state head count w h last tlast shot busy over seen tseen q id raw rawtime polls fresh good bad msum mmax a0 a1 a2 a3 lag waits plus".split()
OFF, REC, FROZEN, DONE = range(4)


class Wait(Exception):
    """a task waits: ms None = until it is woken; then(emu) runs when the time is over; retry = run the waiting call again"""

    def __init__(self, ms=None, then=None, retry=False):
        self.ms, self.then, self.retry = ms, then, retry


class Task:
    def __init__(self, name, prio, regs):
        self.name, self.prio, self.regs, self.flags = name, prio, regs, (0, 0, 0, 0, 0)
        self.wake, self.then, self.retry, self.done = 0, None, True, False


class Cam:
    def __init__(self, kind="exfat", fps=60, size=(720, 480), leftover=None, seed=1, words=True):
        self.blob, self.o = B.program()
        self.sym = self.o.sym
        self.m = boot(kind, small=True)
        e = self.e = self.m.e
        self.m.take()
        self.kind, self.fps, self.size, self.rnd = kind, fps, size, random.Random(seed)
        e.write_bytes(B.AREA, self.blob)
        for seg, at, old, new, what in B.words(self.o):
            assert e.read_bytes(at, 4) == old, what
            if words:
                e.write_bytes(at, new)
        e.dcache.clear()
        self.t, self.nframe, self.lv, self.events, self.tasks, self.cur = 10_000, 0, True, [], [], None
        self.jpgs, self.badw, self.msgs, self.posted, self.made, self.started, self.errors = [], [], [], [], [], [], []
        self.jmin, self.jmax, self.enc_ms, self.big, self.card_rate, self.stub_ret = 40000, 65000, 6, 0, 0, 0x1234
        self.minsp = {}
        # memory as it is after switching on: our areas hold garbage, or what the camera had before it was switched off
        if leftover is None:
            for a, n in ((HEAP[0], HEAP[1] - HEAP[0]), (RING, RINGEND - RING)):
                e.write_bytes(0x40000000 + a, self.rnd.randbytes(4096) * (n // 4096 + 1) if n % 4096 == 0 else (self.rnd.randbytes(4096) * (n // 4096 + 1))[:n])
        else:
            for a, b in (HEAP, (RING, RINGEND), (TCB & 0x3FFFFFFF, (TCB & 0x3FFFFFFF) + 0x74 * 0x1F5)):
                e.write_bytes(0x40000000 + a, leftover.e.read_bytes(0x40000000 + a, b - a))
            for k in range(0x1F5):
                e.w8(TCB + 0x74 * k + 0x23, 0)                    # the kernel starts anew
        self.guard = {(a, b): hashlib.md5(e.read_bytes(0x40000000 + a, b - a)).digest()
                      for a, b in ((HEAP[0], SAFE), (SAFE + 0xC00, STACK), (STACK + STACKSZ, HEAP[1]), (RAW + 691200, RINGEND))}
        self._sensor()
        self._kernel()
        self._card()
        e.w8(UI + 0x97, 1)
        e.w8(0xC14C76D2, 1)
        lo, hi = B.AREA, B.AREA + 0x3000

        def lw(a, sz, v, pc):
            if lo <= pc < hi:
                o = a & 0x3FFFFFFF if a >> 28 in (0, 1, 4, 5, 0xC, 0xD) else None
                mine = o is None and 0xF0000000 <= a < 0xF0100000 or o is not None and (SAFE <= o < SAFE + 0xC00 or STACK <= o < STACK + STACKSZ or RAW <= o < RAW + 691200)
                if not mine:
                    self.badw.append((hex(pc), hex(a)))
        e.log_w, e.watch = lw, dict(pc=(lo, hi))

    # ------------------------------------------------------------ models
    def _sensor(self):
        e = self.e
        self.frames = [0x35A1000, 0x3D8B000, 0x4575000, 0x4D5F000]
        for a in self.frames:
            e.write_bytes(0x40000000 + a, bytes((i * 7 + (a >> 20)) & 255 for i in range(256)) * 2700)
        base = 0x30220044 + e.r32(0x853C9C) + 0x48

        def io(a, sz):
            if base <= a < base + 32:
                return self.frames[(a - base) // 4 % 4] >> 2
            if a == 0x301803E8:
                return (self.nframe - 1) % 4
        e.io_read = io
        e.hooks[0x191BF0] = lambda m: (m.r.__setitem__(0, self.t), True)[1]
        for a in (0x250288, 0x2C4448):
            e.hooks[a] = lambda m: (m.r.__setitem__(0, 0), True)[1]
        w, h = self.size
        if (w, h) != (720, 480):
            e.hooks[0x9BA70] = lambda m: (m.w32(m.r[0], w), m.w32(m.r[1], h), True)[2]

        def enc(m):
            q = m.r[0]
            addr, size, res = m.r32(q + 8), m.r32(q + 12), m.r32(q + 20)
            dst, src, w, h, mx = m.r32(addr), m.r32(addr + 4), m.r32(size), m.r32(size + 4), m.r32(size + 28)
            n = self.rnd.randrange(self.jmin, self.jmax) * m.r32(m.r32(q + 4) + 8) // 85
            f, t = self.nframe, self.t
            d = b"\xff\xd8" + struct.pack("<IIHH", f, src, w, h) + hashlib.sha256(struct.pack("<I", f)).digest() * ((n - 16) // 32) + b"\xff\xd9"
            k, rest = divmod(dst - 0x40000000 - RING, SLOTSZ)
            if rest or not 0 <= k < NSLOT or mx != SLOTSZ:
                self.errors.append("encoder target %#x limit %#x" % (dst, mx))
            m.write_bytes(dst, d[:16] + b"\0" * 32)                # the hardware begins to write at once

            def end(m):
                if len(d) > mx:
                    self.big += 1
                    m.write_bytes(dst, d[:mx])
                    m.w32(res + 8, mx + 1)
                    m.w32(res + 12, 1)
                else:
                    m.write_bytes(dst, d)
                    self.jpgs.append((f, t, dst, d))
                    m.w32(res + 8, len(d))
                    m.w32(res + 12, 0)
            raise Wait(self.enc_ms, end)
        e.hooks[0x2C45DC] = enc
        e.hooks[0x1F2C8] = lambda m: (self.errors.append("error message %#x from %#x" % (m.r[0], m.r[14])), m.r.__setitem__(0, 0), True)[2]

    def _kernel(self):
        e = self.e

        def acre(m):
            p = [m.r32(m.r[0] + 4 * i) for i in range(8)]
            self.made.append(p)
            m.w32(TCB + 0x74 * ID + 0x14, p[2])
            m.w8(TCB + 0x74 * ID + 0x23, 8)
            m.r[0] = ID
            return True

        def sta(m):
            at = TCB + 0x74 * m.r[0]
            if m.r[0] != ID or m.r8(at + 0x23) != 8:
                self.errors.append("start of task %d in state %d" % (m.r[0], m.r8(at + 0x23)))
                m.r[0] = 0xFFFFFFD7
                return True
            p = self.made[-1]
            assert (p[7], p[4]) == (0xC0000000 + STACK, STACKSZ), p
            m.write_bytes(p[7], b"\xA5" * p[4])
            r = [0] * 16
            r[0], r[13], r[14], r[15] = m.r[1], p[7] + p[4], 0xEEEE0000, p[2]
            self.tasks.append(Task("live", p[3], r))
            self.started.append(self.t)
            m.w8(at + 0x23, 1)
            m.r[0] = 0
            return True
        e.hooks[0x2EAC], e.hooks[0x312C] = acre, sta

        def dly(m):
            raise Wait(max(1, m.r[0]), lambda m: m.r.__setitem__(0, 0))
        e.hooks[0x1967EC] = dly

        def post(m):
            self.posted.append((m.r[0], self.t, self.pending(), self.st("state")))
            m.r[0] = 1
            return True
        e.hooks[0x26C8C] = post
        for a in (0x18D44, 0x19803C, 0x33998, 0x33458, 0x199874):
            e.hooks[a] = lambda m: (m.r.__setitem__(0, 0), True)[1]

    def _card(self):
        """photo folder is the current one; a write takes as long as the card needs"""
        e, m = self.e, self.m
        err, cnt, arr = e.alloc(16), e.alloc(64), e.alloc(20 * 400)
        m.call(0x315BE4, DRV, path(e, "\\DCIM\\603YICAM"), err)
        e.call(0x315E8C, DRV, cnt, arr, 0, err)
        e.w32(0xC14093CC, arr)
        e.write_bytes(0xC14C7B4D, b"YDXJ")
        e.w32(UI + 0x70, m.call(0xF3DB0, 1))                      # free space as the camera asks for it after every file
        m.take()
        wr = e.hooks[0x232A94]

        def slow(m):
            if not self.card_rate or self.cur is None:
                return wr(m)
            raise Wait(max(1, m.r[2] * 512 // self.card_rate), wr)
        e.hooks[0x232A94] = slow

        def rcv(m):
            if not self.msgs:
                raise Wait(None, None, True)
            msg = self.msgs.pop(0)
            m.w32(m.r[1], msg)
            m.w32(0xC1409404, m.r32(msg + 8) - 1)                  # the number of the last file, the camera counts on from there
            m.r[0] = 0
            return True
        e.hooks[0x1999A4] = rcv
        e.hooks[0x11BF98] = lambda m: True                        # gives the message back to a pool that we do not have

        def new(m):
            m.w32(0xC1409404, m.r32(m.r[4]) - 1)                   # raw file and picture get the same number
        e.code_hooks[0x121E3C] = new

    # --------------------------------------------------------- scheduler
    def st(self, name):
        return self.e.r32(0x40000000 + SAFE + 4 * FIELDS.index(name))

    def pending(self):
        return self.e.r32(PIPE) + self.e.r32(HDRQ)

    def _switch(self, t):
        e = self.e
        self.cur = t
        e.r[:] = t.regs
        e.n, e.z, e.c, e.v, e.t = t.flags
        if t.then is not None:
            t.then(e)
        if not t.retry:
            e.t = e.r[14] & 1
            e.r[15] = e.r[14] & ~1
        t.then, t.retry = None, True
        try:
            e.run()
            t.done = True
        except Wait as w:
            t.wake = None if w.ms is None else self.t + w.ms
            t.then, t.retry = w.then, w.retry
        except Stop:
            t.done = True
        t.regs, t.flags, self.cur = list(e.r), (e.n, e.z, e.c, e.v, e.t), None
        self.minsp[t.name] = min(self.minsp.get(t.name, 1 << 32), t.regs[13])
        if t.done:
            self.tasks.remove(t)

    def at(self, ms, f):
        self.events.append((self.t + ms, len(self.events), f))

    def run(self, ms, until=None):
        end = self.t + ms
        while not (until and until()):
            f = 1 + self.t * self.fps // 1000 if self.fps else self.nframe
            if self.lv:
                self.nframe = f
            ev = [x for x in self.events if x[0] <= self.t]
            if ev:
                self.events.remove(min(ev))
                min(ev)[2]()
                continue
            rdy = [t for t in self.tasks if t.wake is not None and t.wake <= self.t]
            if rdy:
                self._switch(min(rdy, key=lambda t: t.prio))
                continue
            nxt = min([t.wake for t in self.tasks if t.wake is not None] + [x[0] for x in self.events] + [end])
            if self.t >= end:
                assert until is None, "still waiting after %d ms" % ms
                return
            self.t = max(self.t + 1, min(nxt, end))

    def job(self, name, prio, pc, regs, stop, ms=60000):
        """official code from pc to stop as a task of its own -> registers at the stop"""
        e = self.e
        r = [0xD0D00000 + i for i in range(16)]
        r[13], r[14], r[15] = e.stack_base + 0x60000, 0xBAD0BAD0, pc
        for k, v in regs.items():
            r[k] = v
        t = Task(name, prio, r)

        def halt(m):
            if self.cur is t:
                raise Stop()
        e.code_hooks[stop] = halt
        self.tasks.append(t)
        return t, r, (lambda: self.run(ms, lambda: t.done))

    # ----------------------------------------------------- the camera's events
    def half(self):
        """half press: end of the job 7D548; arguments of the function behind it have to survive"""
        t, r, go = self.job("worker", 0x13, 0x7D564, {}, 0x7EE8C)
        go()
        if t.regs[:12] + t.regs[13:15] != r[:12] + r[13:15]:
            self.errors.append("half press: registers changed")

    def press(self, n=1, before=60, each=200, hdr=False, wait=True):
        """full press: call at 7D668; 7F144 takes the pictures (before = ms until the live view stops)"""
        e = self.e

        def shot(m):
            if m.r[0] != 0x7777:
                self.errors.append("7F144 argument %#x" % m.r[0])
            q = HDRQ if hdr else PIPE
            self.at(before, lambda: setattr(self, "lv", False))
            for k in range(n):
                self.at(before + (k + 1) * each - 20, lambda: e.w32(q, e.r32(q) + 1))
            self.at(before + n * each + 50, lambda: setattr(self, "lv", True))
            raise Wait(before + n * each, lambda m: m.r.__setitem__(0, self.stub_ret))
        e.hooks[0x7F144] = shot
        t, r, go = self.job("worker", 0x13, 0x7D668, {0: 0x7777}, 0x7D66C)
        self.shot_at = self.t
        if not wait:
            return t

        go()
        if t.regs[0] != self.stub_ret or t.regs[4:12] + t.regs[13:14] != r[4:12] + r[13:14]:
            self.errors.append("full press: registers changed")

    def parts(self, photo):
        """a photo lies in memory in several pieces"""
        e, a, out = self.e, getattr(self, "mem", 0x4A000000), []
        for n in (20480, 65536, len(photo)):
            p, photo = photo[:n], photo[n:]
            if p:
                e.write_bytes(a, p)
                out.append((a, len(p)))
                a += len(p) + 0xFFF & ~0xFFF
        self.mem = 0x4A000000 if a > 0x50000000 else a
        return out

    def save(self, num, photo=None, raw=None, wait=True):
        """a message for the save task 121D34: raw file first, then the picture"""
        e = self.e
        if not any(t.name == "save" for t in self.tasks):
            r = [0] * 16
            r[13], r[14], r[15] = e.stack_base + 0x40000, 0xBAD0BAD4, 0x121D34
            self.tasks.append(Task("save", 0x11, r))
        msg = e.alloc(0x200)
        e.write_bytes(msg, bytes(0x200))
        e.w32(msg + 4, 1)
        e.w32(msg + 8, num)
        at = msg + 0xC
        for typ, d in ((0x10000, raw), (0, photo)):
            if d is not None:
                e.w32(at, typ)
                for k, (a, n) in enumerate(self.parts(d)):
                    e.w32(at + 4 + 4 * k, a)
                    e.w32(at + 0x20 + 4 * k, n)
                at += 0x3C
        self.msgs.append(msg)
        for t in self.tasks:
            if t.name == "save" and t.wake is None:
                t.wake = self.t
        if wait:
            self.run(60000, lambda: not self.msgs and all(t.wake is None for t in self.tasks if t.name == "save"))

    def save_hdr(self, num, photo, second=False):
        """HDR: the writer 33658, or the camera's code 95628..95658 (second place that closes such a file)"""
        e, jpg = self.e, 0x49437800
        e.w32(0xC1409404, num - 1)
        e.write_bytes(jpg, photo)
        e.w32(0xC14011D4, jpg)
        e.w32(0xC14014F4, len(photo))
        e.w8(0xC14011D4 + 0x640, 1)
        e.w32(0xC1410AB0, 0)
        e.w32(0xC140E358, 0x777)
        closed = []

        def sem(m):                                              # after the first picture the queue is empty
            if m.r[0] == 0x777 and closed:
                m.w8(0xC14011D4 + 0x640, 0)
                m.w32(HDRQ, 0)
            m.r[0] = 0
            return True
        old = e.hooks[0x198ECC]
        e.hooks[0x198ECC] = sem
        e.code_hooks[0xF1EF8] = lambda m: closed.append(1)
        e.hooks[0xA53B0] = lambda m: (m.r.__setitem__(0, 0), True)[1]
        t, r, go = self.job("hdr", 0x14, 0x95628 if second else 0x33658, {4: UI, 10: 0xC14011D4} if second else {}, 0x95658 if second else 0x32A0)
        go()
        e.w32(HDRQ, 0)
        e.hooks[0x198ECC] = old
        del e.code_hooks[0xF1EF8]
        assert len(closed) == 1, closed

    # ------------------------------------------------------------ results
    def file(self, num, ext="JPG"):
        p = (parse_exfat if self.kind == "exfat" else parse_fat32)(self.m, "YDXJ%04d.%s" % (num, ext))
        return p and p[3]

    def clip(self, num, photo):
        """-> None (file = photo) or dict(ix, frames [(frame number, ms before the shutter)], raw, data); raises on any damage"""
        d = self.file(num)
        assert d is not None and d[:len(photo)] == photo, "photo missing or changed"
        if len(d) == len(photo):
            return None
        total, mark, end = struct.unpack("<III", d[-12:])
        ix = struct.unpack("<256I", d[-1024:])
        assert mark == ix[0] == MARK and d[-2:] == b"\xff\xd9" and total == len(d) - len(photo) and ix[5] == len(photo) and ix[1] == 1, "index"
        fr = []
        for k in range(ix[2]):
            a, n, ago = ix[8 + 3 * k:11 + 3 * k]
            j = d[len(photo) + a:len(photo) + a + n]
            f = struct.unpack("<I", j[2:6])[0]
            was = [x for x in self.jpgs if x[0] == f][-1]
            assert (len(photo) + a) % 512 == 0 and j == was[3] and self.shot_at - was[1] == ago, "picture %d of the clip" % k
            fr.append((f, ago))
        assert all(x[0] < y[0] and x[1] > y[1] for x, y in zip(fr, fr[1:])), "order"
        raw = d[len(photo) + ix[200]:len(photo) + ix[200] + ix[201]] if ix[201] else None
        assert raw is None or any(raw == self.e.read_bytes(0x40000000 + a, 691200) for a in self.frames), "raw frame"
        return dict(ix=ix, frames=fr, raw=raw, data=d)

    def problems(self):
        """everything that must never happen, whatever the test did"""
        out = list(self.errors) + ["our code writes to %s" % (x,) for x in self.badw[:3]]
        for (a, b), h in self.guard.items():
            if hashlib.md5(self.e.read_bytes(0x40000000 + a, b - a)).digest() != h:
                out.append("memory %#x..%#x changed" % (a, b))
        if len(self.made) > 1 or len(self.started) > 1:
            out.append("task made %d times, started %d times" % (len(self.made), len(self.started)))
        out += ["module job posted with a photo under way: %s" % (p,) for p in self.posted if p[2] or p[3] != REC]
        if len(self.posted) > 1 or any(p[0] != self.sym["plus_load"] for p in self.posted):
            out.append("jobs posted: %s" % self.posted)
        return out

    def stack_left(self):
        s = self.e.read_bytes(0xC0000000 + STACK, STACKSZ)
        return len(s) - len(s.lstrip(b"\xA5"))


if __name__ == "__main__":
    c = Cam()
    ph = b"\xff\xd8" + c.rnd.randbytes(3_000_005) + b"\xff\xd9"
    c.run(500)
    print("before the first press:", len(c.jpgs), "pictures,", len(c.made), "tasks")
    c.half()
    c.run(1000)
    c.press()
    c.save(801, ph)
    r = c.clip(801, ph)
    print("clip:", r and (len(r["frames"]), r["frames"][0], r["frames"][-1], r["ix"][253]), "raw", r and r["raw"] is not None, "state", {k: c.st(k) for k in FIELDS[:16]})
    c.run(3000)
    c.press()
    c.save(802, ph)
    r = c.clip(802, ph)
    print("clip:", r and (len(r["frames"]), r["frames"][0], r["frames"][-1], r["ix"][253]), "raw", r and r["raw"] is not None)
    print("problems:", c.problems() or "none", "| stack left", c.stack_left(), "of", STACKSZ, "| jobs", c.posted)
