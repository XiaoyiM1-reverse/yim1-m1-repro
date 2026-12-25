#!/usr/bin/env python3
"""Runs the firmware's own file system on the synthetic card (vdisk.py).
Only the SD host driver's entry points and the RTOS calls are replaced."""
import os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'tools')]
from armemu import Emu, s32
import vdisk

class FS:
    def __init__(self, disk, verbose=False):
        self.d = disk; self.v = verbose
        self.e = e = Emu(); e.max_insn = 60_000_000
        self.log = []            # ('R'/'W', lba, n, name, off, caller)
        self.delays = []
        self.sems = 0
        self.fill = None
        self.ncmd = collections.Counter()
        def ret(v):
            def f(em): em.r[0] = v & 0xFFFFFFFF; return True
            return f
        def rd(em):
            port, lba, n, buf = em.r[0:4]
            nm, off = disk.what(lba)
            self.log.append(('R', lba, n, nm, off, em.r[14], buf))
            if self.v: print('   R lba %d n %d  %s+%d -> %08x' % (lba, n, nm, off, buf))
            if nm[0] in 'MVFbud' or nm.startswith('dir') or n <= 512: em.write_bytes(buf, disk.read(lba, n))
            em.r[0] = 1; return True
        def wr(em):
            port, lba, n, buf = em.r[0:4]
            nm, off = disk.what(lba)
            self.log.append(('W', lba, n, nm, off, em.r[14], buf))
            if self.v: print('   W lba %d n %d  %s+%d' % (lba, n, nm, off))
            disk.write(lba, em.read_bytes(buf, n * 512))
            em.r[0] = 1; return True
        def cap(em): em.w32(em.r[1], disk.total); em.r[0] = 1; return True
        e.hooks[0x2329BC] = rd
        e.hooks[0x232A94] = wr
        for a in (0x23296C, 0x232F78, 0x232FBC, 0x232B6C, 0x2331DC, 0x233254, 0x2332A4, 0x232EB0, 0x233000, 0x233048, 0x232BB0): e.hooks[a] = ret(1)
        e.hooks[0x232EF4] = cap
        e.hooks[0x3124C0] = lambda em: True
        def sem(em): self.sems += 1; em.r[0] = 0; return True
        def dly(em): self.delays.append(em.r[0]); em.r[0] = 0; return True
        for a in (0x198ECC, 0x198D44, 0x1959B4, 0x1957EC, 0x195908): e.hooks[a] = sem
        e.hooks[0x1967EC] = dly
        e.hooks[0x195670] = ret(1)
        e.hooks[0x5384] = ret(0); e.hooks[0x5394] = ret(0)
        def tim(em): em.w32(em.r[0], 0); em.w32(em.r[0] + 4, 1000); em.r[0] = 0; return True
        e.hooks[0x196704] = tim
    def call(self, fn, *a): return s32(self.e.call(fn, *a))
    def take(self):
        l = self.log; self.log = []; return l

def summary(log):
    out = collections.OrderedDict()
    for k, lba, n, nm, off, lr, buf in log:
        key = (k, nm); c = out.setdefault(key, [0, 0]); c[0] += 1; c[1] += n
    return out

if __name__ == '__main__':
    fs, dirs, files = vdisk.example_card()
    m = FS(fs.d, verbose=True)
    m.e.calls = None
    try:
        r = m.call(0xEF628, 0x16, 1)
        print('mount ->', hex(r & 0xFFFFFFFF), 'insn', m.e.icount, 'delays', m.delays, 'sem', m.sems)
    except Exception as ex:
        print('EXC', ex, 'pc', hex(m.e.pc), 'lr', hex(m.e.r[14]), [hex(x) for x in m.e.r[:13]])
        raise
