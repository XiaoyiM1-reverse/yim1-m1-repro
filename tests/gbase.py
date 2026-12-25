"""common start for the checks of 2 in 1: the whole module, message pump, helper functions"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from pump import *
from PIL import Image
OUT = 'work/test/'; bad = 0
def ck(ok, *w):
    global bad
    print('  ok  ' if ok else '  FAIL', *w, flush=True); bad += not ok
one = struct.pack('<4I', 1, 0, 0, 0)
TWO = 0x58 << 24 | 1 | 0x20 | 1 << 9
class Q(P):
    def __init__(self, lang='CHS', words=None):
        super().__init__(lang, words); self.e.max_insn = 12000000
        self.icons = self.e.r8(0xC09B7F0A)
    def var(self, n): return self.e.r32(self.S[n] & 0x0FFFFFFF | 0x40000000)
    def setvar(self, n, v): self.e.w32(self.S[n] & 0x0FFFFFFF | 0x40000000, v)
    def sheet(self): a = self.S['sheet'] & 0x0FFFFFFF | 0x40000000; return [self.e.r32(a + 4 * i) for i in range(5)]
    def setsheet(self, *v):
        a = self.S['sheet'] & 0x0FFFFFFF | 0x40000000
        for i, x in enumerate(v): self.e.w32(a + 4 * i, x)
    def fresh(self, w=0, two=0, more=0):
        e = self.e; e.w32(ROLL, 0); e.w32(SETUP, TWO | (0x100 if two else 0) | more); self.slot = 1; e.w32(0xC09C3038, 1); self.props = {}; self.files.clear(); e.w8(FORMAT, 0); e.w8(0xC140113D, 0); e.w8(0xC140112D, 0)
        for i in (0x1A00, 0): e.call(0x14930C, CTX, i); self.run()
        for v in ('announced', 'asking', 'since', 'dialled', 'owed', 'hidden', 'boxed', 'posted', 'dirty', 'have', 'under', 'joining', 'away', 'asked'):
            if v in self.S: self.setvar(v, 0)
        self.ready(); e.w8(0xC09B7EE8, 1); e.w32(0xC15147C8, 0); e.w32(0xC1513908, 0); self.tick(); self.pump(0x33); self.tick(); e.w32(ROLL, w)
        if w: e.call(self.S['take_over'], 1) if 'take_over' in self.S else None
        self.tick(100, 3); self.jobs.clear(); self.store.clear(); self.log.clear()
    def pic(self, n, below=None): im = self.shot(below); im.save(OUT + n + '.png'); return im
    def plane(self, p=None): return self.e.read_bytes(self.pl[p or self.icons], 720 * 480)
    def region(self, x0, y0, x1, y1, p=None): b = self.plane(p); return b''.join(b[720 * y + x0:720 * y + x1] for y in range(y0, y1))
    def down(self): self.swipedown(); self.tick()
def word(taken, st, size=36, film=1, opt=8): return 0x52 << 24 | size << 16 | taken << 8 | film << 6 | opt | st
import numpy as np
def fast(s, below=None):
    """as Scr.shot, with numpy; below = PIL picture under the planes"""
    P = np.array(s.pal(), dtype=np.int32); im = np.array(below.convert('RGB') if below else Image.new('RGB', (720, 480), (70, 90, 110)), dtype=np.int32)
    for p in (4, 3, 2, 1):
        l = s.e.r8(0xC09B2C40 + p - 1)
        if l > 3: continue
        b = np.frombuffer(s.e.read_bytes(0x40000000 | (DISP[l] & 0x0FFFFFFF), 720 * 480), np.uint8).reshape(480, 720); q = P[b]; a = q[:, :, 3:4]
        im = np.where(a == 255, q[:, :, :3], (im * (255 - a) + q[:, :, :3] * a) // 255)
    return Image.fromarray(im.astype(np.uint8))
SCENE = None
def scene():
    """a stand-in for the live picture, light and dark parts"""
    global SCENE
    if SCENE is None:
        y, x = np.mgrid[0:480, 0:720]; r = np.clip(120 + 110 * np.sin(x / 90.) * np.cos(y / 70.), 0, 255); g = np.clip(130 + 100 * np.sin((x + y) / 110.), 0, 255); b = np.clip(200 - y / 3, 0, 255)
        a = np.stack([r, g, b], 2).astype(np.uint8); a[:, :40] = 0; a[:, 680:] = 0; SCENE = Image.fromarray(a)
    return SCENE
