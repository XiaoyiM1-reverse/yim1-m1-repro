#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The camera on top of simcore: official program + our current program, official start, card, live view, JPEG hardware, GUI task.

Every function of the firmware that is NOT run is entered with replace()/skip() and listed by replaced()."""
import collections
import hashlib
import os
import random
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "tools")]
from simcore import *                                                         # noqa: E402,F403
from simcore import Core, CUR, M32, EmuError, tcb                             # noqa: E402
from m1img import Image                                                       # noqa: E402
import build_f2                                                               # noqa: E402
import vdisk                                                                  # noqa: E402

UI = 0xC1401074
CAM = 0xC140116C
STUB = 0xF0300000                                                             # helper code outside the camera's RAM
SAFE = 0x415D8000                                                             # struct ring of live.c, uncached view
FRAMES = [0x35A1000, 0x3D8B000, 0x4575000, 0x4D5F000]
FIELDS = ("state head count w h last tlast shot busy over seen tseen q id raw rawtime polls fresh good bad msum mmax "
          "addr0 addr1 addr2 addr3 lag waits plus").split()


def from_file(path):
    """the program as the camera unpacks it from a firmware file -> (segments, symbols of our part, sha256 of the file)"""
    import pickle
    import re
    import tempfile
    import m1codec as mc
    import m1patch as mp
    with open(path, "rb") as f:
        raw = f.read()
    h = hashlib.sha256(raw).hexdigest()
    p = os.path.join(ROOT, "work", "cache", "unpacked_%s.pkl" % h[:32])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p):
        with open(p, "rb") as f:
            segs = pickle.load(f)
    else:
        fw = mc.Firmware(raw)
        segs = {n: bytes(mp.Stream(n, bytes(fw.stream(n))).raw) for n in ("text", "rodata", "data")}
        with open(p + ".%d" % os.getpid(), "wb") as f:
            pickle.dump(segs, f)
        os.replace(p + ".%d" % os.getpid(), p)
    sym, name = {}, None
    lst = os.path.join(os.path.dirname(path), "program.lst")
    if os.path.exists(lst):
        for ln in open(lst, encoding="utf-8"):
            m = re.match(r"(\w+):\s*$", ln)
            if m:
                name = m[1]
                continue
            m = re.match(r"\s+([0-9a-f]{8})  ", ln)
            if m and name:
                sym[name], name = int(m[1], 16), None
    return segs, sym, h


class Camera(Core):
    def __init__(self, card="exfat", ours=True, fps=60, seed=1, verbose=True, file=None):
        segs, sym, self.sha = from_file(file) if file else (None, {}, None)
        img = Image(segs)
        self.image_segs = img.segs
        self.own_dma = False                                                  # True while the JPEG stand-in writes one of our pictures
        super().__init__(img)
        self.verbose = verbose
        self.t_real = time.time()
        self.lines = []
        self.repl = {}                                                        # address -> (kind, why)
        self.errors = []
        self.fps = fps
        self.rnd = random.Random(seed)
        self.jpgs = []                                                        # (frame number, ms, address, bytes, quality)
        self.jobs = collections.deque()
        self.gui_lr = None
        self.count = collections.Counter()
        self.sym = {}
        self.regs = {}
        self._same = {}
        self.lv_on = False
        self.frame0 = 0.0
        if file:
            self.sym = sym
        elif ours:
            blob, o = build_f2.program()
            self.o = o
            self.sym = dict(o.sym)
            self.load(build_f2.AREA, blob)
            for seg, at, old, new, what in build_f2.words(o):
                assert bytes(self.read_bytes(at, 4)) == old, "official word at %#x" % at
                self.load(at, new)
        self.dcache.clear()
        # ---- card
        self.fs, self.dirs, self.files = vdisk.example_card(card, small=True)
        self.card = card
        self.disk = self.fs.d
        self.dlog = []
        # ---- helper code: wait r0 ms with the kernel's dly_tsk, then return r1 to the caller of the replaced function
        self.load(STUB, struct.pack("<8I", 0xE92D4010, 0xE1A04001, 0xE59FC00C, 0xE1A0E00F, 0xE12FFF1C, 0xE1A00004, 0xE8BD8010, 0x1967EC))
        self.io_read = Camera._io.__get__(self)
        self.code_hooks[0x55B0] = lambda m: m.start_timer(m.r[0])
        self._start_replacements()
        self._card_host()
        self._jpeg_hardware()
        self._optics()
        self._answers()
        self.hooks[0x25FD8] = Camera._gui
        self.repl[0x25FD8] = ("replaced", "message handler of the main task: our script of button presses runs there")
        self.hooks[0x1F2C8] = Camera._errmsg
        self.repl[0x1F2C8] = ("observed", "error message with number -> counted as a fault, returns 0")

    # ------------------------------------------------------------ output
    def ms(self):
        return self.now() / 1000

    def say(self, *a):
        t = "%9.1f ms  %-10s %s" % (self.ms(), self.who()[:10] if self.r32(CUR) else "-", " ".join(str(x) for x in a))
        self.lines.append(t)
        if self.verbose:
            print(t, flush=True)

    def _errmsg(self):
        self.errors.append((self.r[0], self.r[14] - 4, round(self.ms())))
        self.say("ERROR MESSAGE %d from %#x" % (self.r[0], self.r[14] - 4), "stack", [hex(x) for x in self.back()])
        self.r[0] = 0
        return True

    def back(self, n=10):
        """return addresses on the running task's stack"""
        out, a = [], self.r[13]
        c = self.r32(CUR)
        top = self.r32(c + 0x6C) if c else a + 0x400
        while a < top and len(out) < n:
            v = self.r32(a)
            if (0x2000 < v < 0x43F800 or 0x91B860 <= v < 0x91F000) and not v & 3:
                w = self.r32(v - 4)
                if w >> 24 & 0xF == 0xB or w & 0x0FFFFFF0 == 0x012FFF30:
                    out.append(v)
            a += 4
        return out

    # ------------------------------------------------------------ replacements
    def skip(self, a, why, ret=0, ms=0, say=False):
        def f(m):
            m.count[a] += 1
            if say:
                m.say("skipped %x (%s)" % (a, why), "from %x" % (m.r[14] - 4))
            if ms:
                return m.wait(ms, ret)
            m.r[0] = ret & M32
            return True
        self.hooks[a] = f
        self.repl[a] = ("skipped", why)

    def replace(self, a, fn, why):
        def f(m):
            m.count[a] += 1
            return fn(m)
        self.hooks[a] = f
        self.repl[a] = ("replaced", why)

    def wait(self, ms, ret=0):
        """inside a hook: the calling task sleeps, then the replaced function returns ret"""
        self.r[0], self.r[1] = int(ms), ret & M32
        self.t = 0
        self.r[15] = STUB
        return False

    def replaced(self):
        for a, (k, why) in sorted(self.repl.items()):
            print("  %-7x %-9s %5d x  %s" % (a, k, self.count[a], why))

    # ------------------------------------------------------------ registers
    def _io(self, a, sz):
        if a == 0x30010300:
            return 0
        if a == 0x22810054:
            return int((self.now() - (self.sec or 0)) * 12)
        if a == 0x22810084:
            return 0x20 if self.sec_pending else 0
        if self.lv_on:
            if a == 0x301803E8:
                return (self.frame() - 1) % 4
            if self.lvbase <= a < self.lvbase + 32:
                return FRAMES[(a - self.lvbase) // 4 % 4] >> 2
        f = self.regs.get(a)
        if f is not None:
            return f(self) if callable(f) else f
        k = (self.pc, a)
        n = self._same[k] = self._same.get(k, 0) + 1
        if n % 64 >= 40:                                                      # somebody waits for a bit to change
            v = self.pages.get(a >> 12)
            o = a & 0xFFC
            v = v[o] | v[o + 1] << 8 | v[o + 2] << 16 | v[o + 3] << 24 if v else 0
            return v ^ M32
        return None

    def frame(self):
        return 1 + int((self.now() - self.frame0) * self.fps / 1e6)

    # ------------------------------------------------------------ official start
    def _start_replacements(self):
        def opendrive(m):
            if m.r[0] == 0xB:                                                 # the card: for real
                return False
            m.r[0] = 0
            return True
        self.replace(0x311E34, opendrive, "open a drive: the two flash drives are skipped, the card (0xB) runs for real")
        self.skip(0x2D1DF8, "display start (waits for the display interrupt)")
        self.skip(0x1FDA8, "settings from flash (graphics DMA)")
        self.skip(0x2DE98, "settings from flash, second part")

    def boot(self, first=True):
        """start code 2038 ... main loop of the main task; then the settings a normal camera has"""
        self.reset()
        self.lv_on = False
        self.ready = False
        self.code_hooks[0x262BC] = Camera._mainloop
        self.run_until(lambda m: m.ready, 60000)
        self.code_hooks.pop(0x262BC, None)

    def _mainloop(self):
        if not self.ready:
            self.ready = True
            self.due = 0

    def settings(self):
        w8, w32 = self.w8, self.w32
        w32(UI + 0x5C, 1)
        w8(UI + 0x97, 1)
        w8(UI + 0xB9, 0x7F)                                                   # no scene program
        w8(UI + 0xBF, 0)                                                      # single picture
        w8(UI + 0xC9, 0xE)                                                    # largest size
        w32(UI + 4, 3)                                                        # JPEG fine
        w32(UI + 0x70, 8_000_000)                                             # free space in KB
        w8(CAM + 0x1C, 3)                                                     # pictures go to the card (drive 0xB)
        w8(CAM + 0x24, 0)
        w32(0xC1409894, 256)
        w32(0xC1409890, 240000)
        self.lvbase = 0x30220044 + self.r32(0x853C9C) + 0x48

    def card_in(self):
        """the card as after power-on: official mount with a look into all folders, result stored as at 2A440"""
        self.w32(0xC1409898, M32)
        r = self.call_gui(0x2B768, 1, limit=20000)
        self.w32(0xC1409898, r)
        assert r == 1, "card not accepted: %#x" % r
        self.reads0 = len(self.dlog)

    def liveview(self, on=True):
        self.lv_on = on
        self.w8(0xC14C76D2, 1 if on else 0)
        self.frame0 = self.now()
        if on:
            self.lvgen = getattr(self, "lvgen", 0) + 1
            g = self.lvgen

            def frame(m):
                """interrupt at the end of each live view picture"""
                if not m.lv_on or m.lvgen != g:
                    return
                m.at(m.now() + 1e6 / m.fps, frame)
                m.sub(0x241754)                                               # official interrupt routine of the sensor
                m.sub(0x198D44, m.r32(0xC140E43C), 1)                         # and the signal for the metering task
            self.at(self.now() + 1e6 / self.fps, frame)

    # ------------------------------------------------------------ running
    def run_until(self, cond, limit_ms, real=85):
        end = self.now() + limit_ms * 1000
        t0 = time.time()
        last = [t0]

        def f(m):
            if cond(m):
                return True
            if m.now() >= end:
                raise EmuError("time is over (%d ms) at %#x, %s" % (limit_ms, m.r[15], m.who()))
            t = time.time()
            if t - last[0] > 10:
                last[0] = t
                m.say("... %d M instructions, pc %#x lr %#x" % (m.icount // 1000000, m.r[15], m.r[14]))
            if t - t0 > real * 3:                                                  # seconds of the computer, which runs many tests at once
                raise EmuError("too slow: pc %#x lr %#x task %s, back %s" % (m.r[15], m.r[14], m.who(), [hex(x) for x in m.back()]))
            return False
        self.due = 0
        self.go(until=f)

    def run(self, ms, real=85):
        end = self.now() + ms * 1000
        self.at(end, lambda m: None)
        self.run_until(lambda m: m.now() >= end, ms + 1000, real)

    # ------------------------------------------------------------ GUI: official functions called in the main task
    def gui(self, fn, *args, note=None):
        """queue a call of an official function in the main task and wake that task as the button interrupt does"""
        self.jobs.append((fn, args, note))
        self.at(self.now(), Camera._wake)

    def _wake(self):
        self.sub(0x1957EC, self.r32(0xC140E350), 1)

    def _gui(self):
        if self.gui_lr is None:
            self.gui_lr = self.r[14]
        while self.jobs:
            fn, args, note = self.jobs.popleft()
            if callable(fn):
                fn(self)
                continue
            if note:
                self.say(note)
            for i in range(4):
                self.r[i] = args[i] & M32 if i < len(args) else 0
            self.r[14] = 0x25FD8                                              # come back here afterwards
            self.t = 0
            self.r[15] = fn
            return False
        self.r[14], self.gui_lr = self.gui_lr, None
        return True

    def call_gui(self, fn, *args, limit=5000, note=None):
        """call in the main task and wait for the result"""
        res = []
        self.gui(fn, *args, note=note)
        self.gui(lambda m: res.append(m.r[0]))
        self.run_until(lambda m: res, limit)
        return res[0]

    def block(self, *w):
        a = self.alloc(4 * len(w) + 16)
        for i, x in enumerate(w):
            self.w32(a + 4 * i, x)
        return a

    # ------------------------------------------------------------ card: only the SD host functions are replaced
    def _card_host(self):
        d = self.disk

        def busy(m, n, ret):
            ms = n * 512 / 25e6 * 1000                                        # 25 MB/s
            if m.in_irq or m.irq_off or ms < 1:
                m.us0 += 200 + ms * 1000
                m.due = 0
                m.r[0] = ret
                return True
            return m.wait(max(1, round(ms)), ret)

        def rd(m):
            port, lba, n, buf = m.r[0:4]
            nm, off = d.what(lba)
            m.dlog.append((m.ms(), "R", lba, n, nm, off, m.who()))
            m.write_bytes(buf, d.read(lba, n))
            return busy(m, n, 1)

        def wr(m):
            port, lba, n, buf = m.r[0:4]
            nm, off = d.what(lba)
            m.dlog.append((m.ms(), "W", lba, n, nm, off, m.who()))
            d.write(lba, m.read_bytes(buf, n * 512))
            return busy(m, n, 1)

        def cap(m):
            m.w32(m.r[1], d.total)
            m.r[0] = 1
            return True
        self.replace(0x2329BC, rd, "SD host: read sectors (25 MB/s, the task sleeps)")
        self.replace(0x232A94, wr, "SD host: write sectors (25 MB/s, the task sleeps)")
        self.replace(0x232EF4, cap, "SD host: capacity")
        for a in (0x23296C, 0x232F78, 0x232FBC, 0x232B6C, 0x2331DC, 0x233254, 0x2332A4, 0x232EB0, 0x233000, 0x233048, 0x232BB0):
            self.skip(a, "SD host: set-up of the card", 1)
        self.skip(0x3124C0, "SD host: power", 0)

    # ------------------------------------------------------------ JPEG hardware: two engines, jobs are started by 2C4448 and
    #                                                              collected by 2C45DC (possibly later, with other block addresses)
    SIZES = {1: (0x14, 0x14, 0x34, 0xC, 0x20), 2: (0x18, 0x14, 0x4C, 8), 3: (0x58, 0x4C, 0x8C, 0x30, 4)}

    def _jpeg_hardware(self):
        self.jmin, self.jmax = 40000, 65000
        self.engines = {1: None, 2: None}
        self.photo_jobs = 0
        self.stills = []                                                      # (n-th, w, h, address, bytes)
        self.skip(0x250288, "JPEG hardware: clock on/off")

        def content(m, w, h, mx, qual, src):
            t = m.r32(CUR)
            if m.sym.get("live_task") == m.r32(t + 0x14):                     # a live view picture: depends on the frame
                nf = m.frame()
                n = m.rnd.randrange(m.jmin, m.jmax) * qual // 85
                return nf, b"\xff\xd8" + struct.pack("<IIHH", nf, src, w, h) + hashlib.sha256(struct.pack("<I", nf)).digest() * ((n - 16) // 32) + b"\xff\xd9", 5500
            m.photo_jobs += 1                                                 # part of a photo: depends only on its number and size
            k = m.photo_jobs
            r = random.Random(k * 7919 + w)
            n = int(min(max(w * h * r.uniform(0.28, 0.42), 3000), mx * 0.8 if 0 < mx < 1 << 28 else 1 << 28))
            blk = hashlib.sha256(b"%d %d %d" % (k, w, h)).digest()
            d = b"\xff\xd8" + struct.pack("<IIHH", k, 0, w, h) + blk * ((n - 16) // 32) + b"\xff\xd9"
            return -k, d, 4000 + w * h / 100

        def start(m):
            q = m.r[0]
            kind = m.r32(q)
            blocks = [m.r32(q + 4 + 4 * i) for i in range(5)]
            if m.engines[1] is not None and m.engines[2] is not None:         # both at work: the caller waits, as in the real function
                m.r[0], m.r[1] = 1, q
                m.t = 0
                m.r[15] = STUB + 0x60
                return False
            e = 1 if m.engines[1] is None else 2
            if kind == 3 and m.engines[e] is None:                            # search for the quality that fits the wanted size
                job = m.engines[e] = {"what": "search", "done": False, "who": m.who(),
                                      "data": [bytearray(m.read_bytes(x, n)) for x, n in zip(blocks, m.SIZES[kind])]}
                job["data"][0][0x35] = 92
                job["data"][4][0:4] = bytes(4)
                m.w8(q + 0x19, e)

                def found(mm):
                    job["done"] = True
                m.at(m.now() + 80000, found)
                m.r[0] = 0
                return True
            if kind != 1 or m.engines[e] is not None:
                raise EmuError("JPEG hardware: job kind %d from %#x, engines %s" % (kind, m.r[14] - 4, {k: v and v["what"] for k, v in m.engines.items()}))
            A, B, C, D, E = blocks
            w, h, mx, dst, src, qual = m.r32(C), m.r32(C + 4), m.r32(C + 0x1C), m.r32(B), m.r32(B + 4), m.r8(A + 8)
            nf, d, us = content(m, w, h, mx, qual, src)
            m.w8(q + 0x19, e)
            job = m.engines[e] = {"what": "%dx%d q%d" % (w, h, qual), "done": False, "who": m.who(),
                                  "data": [m.read_bytes(x, n) for x, n in zip(blocks, m.SIZES[kind])]}
            half = len(d) // 2
            if len(d) <= mx or nf < 0:
                m.own_dma = nf >= 0
                m.write_bytes(dst, d[:half])
                m.own_dma = False

            def done(mm):
                r = bytearray(job["data"][4])
                if len(d) > mx and nf >= 0:
                    struct.pack_into("<2I", r, 8, mx + 1, 1)
                else:
                    mm.own_dma = nf >= 0
                    mm.write_bytes(dst + half, d[half:])
                    mm.own_dma = False
                    struct.pack_into("<2I", r, 8, len(d), 0)
                    (mm.jpgs if nf >= 0 else mm.stills).append((nf, mm.ms(), dst, d, qual, job["who"]))
                job["data"][4] = bytes(r)
                job["done"] = True
                if nf < 0:
                    mm.say("JPEG hardware: %s finished, %d bytes at %x" % (job["what"], len(d), dst))
            m.at(m.now() + us, done)
            m.r[0] = 0
            return True

        def collect(m):
            q = m.r[0]
            e = m.r8(q + 0x19)
            job = m.engines.get(e)
            if job is None:
                raise EmuError("JPEG hardware: collect without a job, engine %d from %#x" % (e, m.r[14] - 4))
            if not job["done"]:                                               # sleep 1 ms, then ask again
                m.r[0], m.r[1] = 1, q
                m.t = 0
                m.r[15] = STUB + 0x20
                return False
            for i, b in enumerate(job["data"]):
                m.write_bytes(m.r32(q + 4 + 4 * i), bytes(b))
            m.engines[e] = None
            m.r[0] = 0
            return True
        # helper: wait 1 ms and jump back to 2C45DC with the same arguments
        for at, back in ((0x20, 0x2C45DC), (0x60, 0x2C4448)):
            self.load(STUB + at, struct.pack("<10I", 0xE92D4010, 0xE1A04001, 0xE59FC014, 0xE1A0E00F, 0xE12FFF1C, 0xE1A00004,
                                             0xE8BD4010, 0xE59FC004, 0xE12FFF1C, 0x1967EC) + struct.pack("<I", back))
        self.replace(0x2C4448, start, "JPEG hardware: start one picture on one of the two engines")
        self.replace(0x2C45DC, collect, "JPEG hardware: wait for the end (live view 5.5 ms, photo 200 ms; the second half arrives late)")

    # ------------------------------------------------------------ lens, sensor, picture processor
    def _optics(self):
        self.replace(0x36E51C, lambda m: m.wait(250, 0), "half press in task 357278: focus and exposure metering (250 ms)")
        self.skip(0x37000C, "metering task 3548AC: list of computing steps (needs calibration data from flash) -> none")
        self.skip(0x218A38, "memory DMA: wait until a buffer is filled", 0, ms=1)

    # ------------------------------------------------------------ interrupts of the picture hardware, in general
    LO, HI = 0x210000, 0x2F6000                                               # hardware drivers of the firmware

    def _answers(self, ms=3.0):
        """a task that waits inside a hardware driver gets, 3 ms later, the interrupt it waits for: the semaphore (only those
        created with count 0, never a lock) is signalled or the flag pattern is set.  Everything else in the driver is real."""
        self.isem = {}
        self.painted, self.used, self.sizes = {}, {}, {}
        self.answered = collections.Counter()
        self.forced = collections.Counter()

        def created(m):
            m.isem[m.r[4]] = m.r32(m.r[6] + 8)
        self.code_hooks[0x198C90] = created

        def switched(m, new):
            t = m.last_task
            m.last_task = new
            if m.r[15] == m.r32(new + 0x14) and m.r[13] == m.r32(new + 0x6C):
                m.paint(new)
            wait, book = ms, m.answered
            if not t or m.r8(t + 0x23) != 2:
                return
            spec, obj, pat = m.r32(t + 0x28), m.r32(t + 0x2C), m.r32(t + 0x3C)
            if m.LO <= m.r32(t + 0x14) < m.HI and not (obj == m.r32(0xC1459AFC) and spec in (0xC09CF114, 0xC09CF120)):
                return                                                        # tasks of the drivers wait for work, except for the end of a copy (DMA, 211BD4)
            if spec in (0xC09CF114, 0xC09CF120):
                fn, args = 0x198D44, (obj, pat)
                if m.isem.get(obj, 1):                                        # may be a lock: only if nobody gives it back in 25 ms
                    wait, book = 25.0, m.forced
            elif spec in (0xC09CF090, 0xC09CF09C):
                fn, args = 0x1957EC, (obj, pat)
            else:
                return
            tr = m.trace(t, 3)
            if len(tr) < 2 or not m.LO <= tr[1] < m.HI:
                return
            n = m.r32(t + 0x70)

            def answer(mm):
                if mm.r8(t + 0x23) == 2 and mm.r32(t + 0x70) == n and mm.r32(t + 0x2C) == obj and mm.r32(t + 0x28) == spec:
                    book[tr[1] - 4] += 1
                    mm.sub(fn, *args)
            m.at(m.now() + wait * 1000, answer)
        self.last_task = 0
        self.on_switch = switched
        self.repl[self.LO] = ("answered", "waits inside the drivers %x..%x: interrupt comes after %g ms" % (self.LO, self.HI, ms))

    # ------------------------------------------------------------ stacks: painted when a task starts, looked at in the end
    def paint(self, t):
        self.stack_used(t)
        base = self.r32(t + 0x6C) - self.r32(t + 0x18)
        self.write_bytes(base, b"\xA5" * (self.r[13] - base))
        self.painted[t] = self.r32(t + 0x14)

    def stack_used(self, t):
        """most bytes ever used by the task in this TCB since it was started for the first time"""
        ent = self.painted.get(t)
        if ent is None:
            return 0
        top, size = self.r32(t + 0x6C), self.r32(t + 0x18)
        s = self.read_bytes(top - size, size)
        used = len(s.lstrip(b"\xA5"))
        self.used[ent] = max(self.used.get(ent, 0), used)
        self.sizes[ent] = size
        return self.used[ent]

    def stacks(self):
        for i, ent, s, pr, t in self.tasks():
            self.stack_used(t)
        return {e: (self.used[e], self.sizes[e]) for e in sorted(self.used)}

    # ------------------------------------------------------------ our state
    def ring(self):
        d = {n: self.r32(SAFE + 4 * i) for i, n in enumerate(FIELDS)}
        d["name"] = ("OFF", "REC", "FROZEN", "DONE")[d["state"]] if d["state"] < 4 else hex(d["state"])
        return d

    def our_task(self):
        i = self.r32(SAFE + 4 * FIELDS.index("id"))
        if not 0 < i < 0x1F5 or self.r32(tcb(i) + 0x14) != self.sym.get("live_task"):
            return None
        return i, self.r8(tcb(i) + 0x23)
