"""screen emulator: flashed program 3.2-f2, official pages, dispatcher 1499CC, page switch 14930C, screen task 5A484 with display buffers.
With the module: class Mod in modscr.py.

  s = Scr('CHS'); s.touch(...); s.key(...); s.shot().save(...)"""
import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import gui
from PIL import Image
CTX, PHOTO = 0xC09BBF58, 0xC09B8088
D0, D1, D2, D3, D5, UP, DN, LF, RT = 0x400D0, 0x400D1, 0x400D2, 0x400D3, 0x400D5, 0x400D6, 0x400D7, 0x400D8, 0x400D9
DISP = {0: 0xBBD000 << 2, 1: 0xBEF400 << 2, 2: 0xC21800 << 2, 3: 0xC53C00 << 2}
class Scr:
    def __init__(self, lang='CHS'):
        e = self.e = gui.new(lang); self.log = []; self.req = []; self.copies = []
        for a in (0x566EC, 0x568C4, 0x56900, 0x559A0, 0x567E4, 0x59E64, 0x3559D8): e.hooks.pop(a, None)
        ret = gui.ret
        for a in (0x198D44, 0x198ECC): e.hooks[a] = ret(0)
        def dma(m):
            d, s, n = (m.r[0] << 2) & 0x0FFFFFFF, (m.r[1] << 2) & 0x0FFFFFFF, m.r[2] << 2
            self.copies.append((d, s, n)); m.write_bytes(0x40000000 | d, m.read_bytes(0x40000000 | s, n)); m.r[0] = 1; return True
        e.hooks[0x1AFC4] = e.hooks[0x1923E0] = dma
        self.pl = {p: 0x40000000 + 4 * e.call(0x51E28, p) for p in (1, 2, 3, 4)}
        def clr(m):
            p = m.r[1] & 255
            if p in self.pl: m.write_bytes(self.pl[p], bytes([m.r[0] & 255]) * (720 * 480))
            m.r[0] = 0; return True
        e.hooks[0x4A198] = clr
        def rec(name, n=2):
            def f(m): self.log.append((name,) + tuple('%x' % m.r[k] for k in range(n)))
            return f
        e.code_hooks[0x14930C] = rec('OPEN'); e.code_hooks[0x15A7E0] = rec('SETPROP')
        def post(m): self.log.append(('POST', '%x' % m.r[0], '%x' % m.r[1])); m.r[0] = 0; return True
        e.hooks[0x14DEFC] = post
        def request(m): self.req.append([m.r32(m.r[0] + 4 * i) for i in range(3)]); self.log.append(('DRAW', '%x' % self.req[-1][0], '%x' % self.req[-1][1])); m.r[0] = 0; return True
        e.hooks[0x56984] = request
        def job(m): self.log.append(('JOB', '%x' % m.r[0], m.read_bytes(m.r[1], min(m.r[2], 16)).hex() if m.r[2] else '')); m.r[0] = 1; return True
        e.hooks[0x26C8C] = job; e.hooks[0x581B0] = lambda m: True; e.hooks[0x14E734] = ret(1)
        e.w32(CTX + 0x180, 0xFFFFFFFF); e.w32(CTX + 0x184, 0xC09CBAC0)
        e.call(e.r32(0xC09CBAC0 + 0x41C), e.r32(0xC09CBAC0 + 0x444), 0)      # fills the colour table of the bitmaps as the start pages do
        e.w32(CTX + 0x184, PHOTO); e.call(e.r32(PHOTO + 0x440), PHOTO)
        for a, v in ((0xC15147B4, 0), (0xC15147C0, 0), (0xC09C306C, 1), (0xC09C3038, 1), (0xC14010C4, 80)): e.w32(a, v)
        e.w8(0xC1514787, 0); self.fx = {}
        self.o = None
        self.log.clear(); self.req.clear(); self.draw(e.r32(PHOTO + 0x41C), 0xF)
    def draw(self, fn, mask, flag=0):
        """what the screen task does with a request: official 5A484(0)"""
        e = self.e; e.w32(0xC1417DCC, fn); e.w32(0xC1417DD0, mask); e.w8(0xC1417DD4, flag); n = e.icount; e.call(0x5A484, 0); self.last = e.icount - n
    def run(self):
        q, self.req[:] = list(self.req), []
        for f, m, g in q: self.draw(f, m, g & 255)
    def ev(self, i, x=None, y=None, param=None):
        e = self.e; m, q, d = e.alloc(0x40), e.alloc(0x20), e.alloc(0x40); self.log.clear()
        e.write_bytes(d, (struct.pack('<Ihhhhhh', 1, x, y, -1, -1, -1, -1) if x is not None else b'') + bytes(16))
        e.w32(q, i if param is None else param); e.w32(q + 4, d if x is not None else 0); e.w32(m, 0); e.w32(m + 4, 0); e.w32(m + 8, i); e.w32(m + 12, q)
        e.call(0x1499CC, CTX, m); self.run(); return list(self.log)
    def tap(self, x, y): return self.ev(D0, x, y) + self.ev(D1, x, y)
    def swipe(self, x0, y0, x1, y1):
        k = (RT if x1 > x0 else LF) if abs(x1 - x0) > abs(y1 - y0) else (DN if y1 > y0 else UP)
        return self.ev(D0, x0, y0) + self.ev(D3, (x0 + x1) // 2, (y0 + y1) // 2) + self.ev(k, x1, y1) + self.ev(D1, x1, y1)
    def double(self, x, y): return self.ev(D0, x, y) + self.ev(D1, x, y) + self.ev(D0, x, y) + self.ev(D2, x, y) + self.ev(D1, x, y)
    def page(self): return self.e.r32(self.e.r32(CTX + 0x184))
    def roll(self): return dict(zip('state film size taken date finder wound shown'.split(), (self.e.r32(self.o.sym['roll'] + 4 * i) for i in range(8))))
    def pal(self):
        """palette as the hardware has it: official table, plus what 524A4 has put into the copy in memory (colours of own_colours)"""
        P = [tuple(gui.IM.read(0x54E234 + 4 * ((v - 0x14) & 255), 4)) for v in range(256)]; b = gui.IM.read(0x534654, 80)
        for i in range(20): P[i] = tuple(b[4 * i:4 * i + 4])
        for v in list(range(0xDC, 0xEB)) + [0xF3, 0xFD, 0xFE, 0xFF]:                                # YCbCr back to RGB
            w = self.e.r32(0xC150B9EC + 4 * v); Y, A = w >> 8 & 255, w & 255                         # word: Cr ^ 80, Cb ^ 80, Y, alpha (218224; red = 7FD64DFF)
            cr, cb = (w >> 24 ^ 0x80) - 128, (w >> 16 & 255 ^ 0x80) - 128
            P[v] = tuple(max(0, min(255, round(c))) for c in (Y + 1.402 * cr, Y - .344 * cb - .714 * cr, Y + 1.772 * cb)) + (A,)
        return P
    def shot(self, below=None):
        """display buffers over the picture plane: plane 1 is the top one"""
        P = self.pal(); im = below.copy() if below else Image.new('RGB', (720, 480), (70, 90, 110)); px = im.load()
        for p in (4, 3, 2, 1):
            l = self.e.r8(0xC09B2C40 + p - 1)
            if l > 3: continue
            b = self.e.read_bytes(0x40000000 | (DISP[l] & 0x0FFFFFFF), 720 * 480)
            for i, v in enumerate(b):
                r, g, c, a = P[v]
                if a == 255: px[i % 720, i // 720] = (r, g, c)
                elif a:
                    q = px[i % 720, i // 720]; px[i % 720, i // 720] = tuple((s * (255 - a) + t * a) // 255 for s, t in zip(q, (r, g, c)))
        return im
