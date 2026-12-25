#!/usr/bin/env python3
"""touchsim.py: runs the REAL panel driver task (0x323698) and the REAL touch task (0xEDB8C) of 3.2-cn as two co-operative tasks
with a virtual millisecond clock. Input = raw 18-byte panel reports, output = messages posted to the GUI queue (0x126D9C)."""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
from armemu import Emu, EmuError, MAGIC_RET
M = 0xffffffff


class Block(Exception):
    pass


class Task:
    def __init__(self, name, entry, sp):
        self.name = name; self.r = [0] * 16; self.r[15] = entry; self.r[14] = MAGIC_RET; self.r[13] = sp
        self.f = (0, 0, 0, 0); self.wait = None; self.wake = None


FLG = {0xC1469AF0: 0x51, 0xC1469AF4: 0x52, 0xC1469AF8: 0x53, 0xC140E64C: 0x54}
SEM = {0xC1469AEC: 0x61, 0xC140E5E4: 0x62, 0xC140E554: 0x63}


class Sim:
    def __init__(self, patch=None, sample_hook=None):
        e = self.e = Emu(); self.t = 0.0; self.out = []; self.samples = []; self.raw = b'\xff' * 18
        e.max_insn = 5_000_000
        self.flags = {v: 0 for v in FLG.values()}
        for a, v in list(FLG.items()) + list(SEM.items()): e.w32(a, v)
        e.w32(0xC140E798, 0x71); e.w32(0xC14E1248, 0x81)
        for a, v in (patch or {}).items(): e.w32(a, v)
        h = e.hooks
        h[0x1959B4] = self.twai; h[0x1957EC] = self.setf; h[0x195908] = self.clrf
        ok = self.ret(0)
        h[0x198ECC] = ok; h[0x198D44] = ok; h[0x199AF8] = ok; h[0x1967EC] = self.dly
        h[0x191BF0] = lambda e: self.r0(int(self.t))
        h[0x322B60] = self.i2c; h[0x322BAC] = ok; h[0x229F40] = ok; h[0x2F8668] = ok; h[0x3238D4] = lambda e: self.frag()
        h[0x3227D8] = self.libstart; h[0x126D9C] = self.post; h[0xA50C4] = ok
        h[0x26710] = lambda e: True
        # initial state as set by 0xED434 / 0xED8A0
        e.call(0xED8A0, 720, 480); e.w32(0xC09B56D0, 0xFF); e.w32(0xC09B56D4, 9)
        e.call(0xED1B0, e.r32(0xC09B56E0)); e.call(0x32243C, 0xC09B56E4); e.w32(0xC159CC78, 1)
        self.flags[0x54] = 1                       # touch enabled
        if sample_hook is None:
            e.code_hooks[0xEDC1C] = self.sample
        self.tasks = [Task('driver', 0x323698, 0xF0100000), Task('touch', 0xEDB8C, 0xF0200000)]
        self.settle()

    # ---- hooks
    def r0(self, v): self.e.r[0] = v & M; return True
    def ret(self, v): return lambda e: self.r0(v)
    def frag(self): return True
    def libstart(self, e): self.flags[0x51] |= 1; return self.r0(0)
    def setf(self, e): self.flags[e.r[0]] = self.flags.get(e.r[0], 0) | e.r[1]; return self.r0(0)
    def clrf(self, e): self.flags[e.r[0]] = self.flags.get(e.r[0], 0) & e.r[1]; return self.r0(0)
    def twai(self, e):
        tmo = e.r32(e.r[13]); f = self.flags.get(e.r[0], 0)
        if f & e.r[1]:
            if e.r[3]: e.w32(e.r[3], f)
            if e.r[2] & 0x20: self.flags[e.r[0]] = 0
            return self.r0(0)
        if tmo == 0: return self.r0(-50)
        raise Block(('flg', e.r[0], e.r[1], None if tmo == M else self.t + tmo))
    def dly(self, e): raise Block(('dly', self.t + e.r[0]))
    def i2c(self, e):
        e.write_bytes(e.r[1], self.raw[:e.r[2]]); self.i2cargs = (e.r[0], e.r[2]); return self.r0(0)
    def post(self, e):
        d = e.read_bytes(e.r[1], 0x18); i, n, x, y, x2, y2 = struct.unpack('<Iihhhh', d[:16])
        self.out.append((round(self.t, 1), i, n, x, y, x2, y2)); return self.r0(0)
    def sample(self, e):
        p = e.r[0]; v = struct.unpack('<10h', e.read_bytes(p, 20)); self.samples.append((round(self.t, 1), v[0], v[1], v[2], v[9]))

    # ---- scheduler
    def runtask(self, k):
        e = self.e; e.r[:] = k.r; e.n, e.z, e.c, e.v = k.f
        try:
            e.run(); k.wait = ('end',)
        except Block as b:
            k.wait = b.args[0]
        k.r = list(e.r); k.f = (e.n, e.z, e.c, e.v)
    def ready(self, k):
        w = k.wait
        if w is None: return True
        if w[0] == 'dly' and self.t >= w[1]: k.r[0] = 0; k.r[15] = k.r[14]; return True
        if w[0] == 'flg':
            if self.flags.get(w[1], 0) & w[2]: return True      # call is repeated, now succeeds
        return False
    def settle(self):
        for _ in range(2000):
            for k in self.tasks:
                if k.wait != ('end',) and self.ready(k): self.runtask(k); break
            else: return
        raise RuntimeError('no idle')
    def until(self, t):
        while True:
            w = [k.wait[1] for k in self.tasks if k.wait and k.wait[0] == 'dly' and k.wait[1] <= t]
            if not w: break
            self.t = max(self.t, min(w)); self.settle()
        self.t = t; self.settle()
    def report(self, t, f1=None, f2=None):
        """panel interrupt at time t; f = (state 1 down / 2 move / 3 up, x, y)"""
        self.until(t); b = bytearray(b'\xff' * 18)
        for i, f in enumerate((f1, f2)):
            if f:
                s, x, y = f; b[6 * i:6 * i + 6] = bytes([(i + 1) << 3 | s, x >> 4 & 255, y >> 4 & 255, (x & 15) << 4 | y & 15, 20, 20])
        self.raw = bytes(b); self.flags[0x51] |= 8; self.settle()


NAME = {0x400D0: 'PRESS', 0x400D1: 'RELEASE', 0x400D2: 'DOUBLETAP', 0x400D3: 'DRAG', 0x400D5: 'LONGPRESS', 0x400D6: 'FLICK up(D6)', 0x400D7: 'FLICK down(D7)',
        0x400D8: 'FLICK left(D8)', 0x400D9: 'FLICK right(D9)', 0x400DA: 'PINCH closer(DA)', 0x400DB: 'PINCH apart(DB)'}


def gesture(s, t0, pts, dt, up=True):
    """pts = list of (x,y) one per report"""
    t = t0
    for i, (x, y) in enumerate(pts):
        s.report(t, (1 if i == 0 else 2, int(x), int(y))); t += dt
    if up: s.report(t, (3, int(pts[-1][0]), int(pts[-1][1])))
    s.until(t + 500); return t


def show(s, t0=0):
    for o in s.out: print('   %7.1f ms  %#x %-16s n=%d  (%d,%d) (%d,%d)' % (o[0] - t0, o[1], NAME.get(o[1], '?'), o[2], o[3], o[4], o[5], o[6]))


if __name__ == '__main__':
    dt = float(sys.argv[1]) if len(sys.argv) > 1 else 10
    print('report interval', dt, 'ms')
    s = Sim(); print('i2c after start; tasks wait:', [k.wait for k in s.tasks])
    print('tap'); s.out.clear(); t = gesture(s, 1000, [(300, 200)] * 6, dt); show(s, 1000); print('   i2c read (reg,len)', s.i2cargs)
    print('fast swipe right -> left, 500 px in 100 ms'); s.out.clear(); n = int(100 / dt); t = gesture(s, 3000, [(600 - 500 * i / n, 240) for i in range(n + 1)], dt); show(s, 3000)
    print('slow drag left 300 px in 1000 ms, then stop 100 ms'); s.out.clear(); n = int(1000 / dt)
    t = gesture(s, 6000, [(500 - 300 * i / n, 240) for i in range(n + 1)] + [(200, 240)] * int(100 / dt), dt); show(s, 6000)
    print('raw samples seen by the touch task in the slow drag:', len([x for x in s.samples if 6000 <= x[0] < 7300]))
