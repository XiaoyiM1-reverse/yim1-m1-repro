"""GUI emulator of the flashed program 3.2-f2.  DRAM seen at 0 / 40000000 / C0000000 is one memory, the official loader of the
language block and all page constructors run as at the camera's start.

  e = new('CHS')            camera after the start, no module
  lk = put(e)               module bytes into memory (as the loader does), returns the build result; e.call(lk.sym['look_install'])
  page(e, value)            opens the colour mode page with the official draw function -> picture planes"""
import os, sys, struct
from common import *
import f2image as lib, nd1res as R
from armemu import Emu
IM = lib.image()
ND1 = lib.nd1()
PAGE, CTX, INDEX = 0xC09C55E0, 0xC09BBF58, 0xC09C5A30
COPY, CURR, PACKED = 0xC1414E3C, 0xC1415EDC, 0xC1410F1C
ENUMW, DIAL, GUISLOT = 0xC140108C, 0xC1401074 + 0xA9, 0xC09C3038

class E3(Emu):
    def __init__(self, image=IM):
        self.phys = {}
        Emu.__init__(self, image)
    def _page(self, p):
        g = self.pages.get(p)
        if g is None:
            q = p & 0x1FFFF if p >> 17 in (0, 2, 6) else p
            g = self.phys.get(q)
            if g is None: g = self.phys[q] = bytearray(1 << 12)
            self.pages[p] = g
        return g

    def alias(self):
        """the emulator fetches code only from pages it knows: enter every page of the DRAM under its three addresses"""
        for q, g in list(self.phys.items()):
            if q < 0x20000: self.pages[q] = self.pages[q | 0x40000] = self.pages[q | 0xC0000] = g
            else: self.pages[q] = g
    def copy(self):
        """the same memory and hooks, independent from now on"""
        c = E3.__new__(E3); c.__dict__.update(self.__dict__); c.phys = {k: bytearray(v) for k, v in self.phys.items()}; c.pages = {}; c.alias()
        c.r = [0] * 16; c.r[13] = self.stack_base + 0x80000; c.icount = 0; c.hooks = dict(self.hooks); c.code_hooks = dict(self.code_hooks); c.log_w = c.log_r = None
        c.dcache = {}; return c   # decoded instructions belong to one emulator

def ret(v):
    def f(e): e.r[0] = v; return True
    return f

def new(code='CHS', ctors=True, image=IM):
    e = E3(image); e.io_read = lambda a, s: 0; e.max_insn = 200_000_000
    def hdr(e): s = e.r[2]; e.write_bytes(e.r[1], ND1[s * 512:s * 512 + 512]); e.r[0] = 0; return True
    def sec(e): s = e.r[0] - 0xB000; n = e.r[1]; e.write_bytes(e.r[2], ND1[s * 512:(s + n) * 512]); e.r[0] = 1; return True
    e.hooks[0x2DDDC] = hdr; e.hooks[0xF4A0C] = sec
    t = e.alloc(16); e.write_bytes(t, b'LANG=' + code.encode() + b'\0'); lid = e.call(0x2E4A8, t)
    assert e.call(0x2DE98) == 1 and e.call(0x2E5F4, lid, 0) == 1
    e.lid = lid
    e.call(0x214F74, 720); e.call(0x214F7C, 480); e.w32(0xC1417DC8, 0xFF)
    for a in (0x566EC, 0x568C4, 0x56900, 0x559A0, 0x567E4, 0x59E64, 0x3559D8): e.hooks[a] = ret(0)
    e.hooks[0x2D40] = lambda e: (e.dcache.clear(), True)[1]                 # icache_flush
    e.dropped = []; e.hooks[0x2CE8] = lambda e: (e.dropped.append((e.r[0], e.r[1])), True)[1]
    e.jobs = []; e.hooks[0x26C8C] = lambda e: (e.jobs.append((e.r[0], e.read_bytes(e.r[1], e.r[2]) if e.r[2] else b'')), e.r.__setitem__(0, 1), True)[2]
    if ctors:
        for i in range(54):
            p = IM.u32(0x61BB10 + 4 * i); c = IM.u32(p + 0x418)
            if c:
                try: e.call(c, p, 0)
                except Exception as x: print('constructor', hex(p), x)
    e.w8(DIAL, 2)                                                            # P: slot 1
    return e
def setval(e, prop, v, slots=range(8)):
    for s in slots:
        e.w32(COPY + 4 * (prop * 8 + s), v); e.w32(CURR + 4 * (prop * 8 + s), v)
def planes(e): return {p: 0x40000000 + 4 * e.call(0x51E28, p) for p in (1, 2, 3, 4)}
def clear(e):
    for a in planes(e).values(): e.write_bytes(a, b'\x18' * (720 * 480))
PAL = [tuple(IM.read(0x54E234 + 4 * ((v - 0x14) & 255), 4)) for v in range(256)]
def shot(e, thumbs=(), bg=(25, 25, 25)):
    from PIL import Image as PI
    q = PI.new('RGB', (720, 480), bg)
    for x, y, im in thumbs: q.paste(im, (x, y))
    p = q.load()
    for k, a in planes(e).items():
        b = e.read_bytes(a, 720 * 480)
        for i, v in enumerate(b):
            if v != 0x18:
                c = PAL[v]
                if c[3]: p[i % 720, i // 720] = c[:3]
    return q
def put(e):
    """the module file in memory as the loader leaves it (physical 015DA000), variables 0; returns the symbols"""
    f, o = built()
    e.write_bytes(0x415DA000, f); e.write_bytes(0x415FE000, bytes(0x1000)); e.alias(); e.dcache.clear()
    e.dis = 0                                                                # no kernel here: count that switching off and on is balanced
    def off(m): m.dis += 1; return True
    def on(m): m.dis -= 1; return True
    e.hooks[0x5118] = off; e.hooks[0x515C] = on
    e.o = o; return o
def install(e): e.call(e.o.sym['look_install']); assert e.dis == 0
def flag(e): return e.r32(0xC1411088)
def slot(e, s):
    for b in range(1, 9):
        e.w8(DIAL, b)
        if e.call(0x40A28) == s: return
    raise ValueError(s)
def drawn_texts(e):
    """hook: text number, string and glyph slots that the official text functions fetch"""
    e.texts = []
    def f(m): e.texts.append(m.r[0])
    e.code_hooks[0x2EB70] = f
def pictures(e, picks):
    """list of (x, y, image) from the numbers that the page hands to the picture function 15FDC0"""
    import io
    from PIL import Image as PI
    out = []
    for i, k in enumerate(picks):
        a, n = e.r32(0x406B9264 + 8 * k), e.r32(0x406B9268 + 8 * k)
        out.append((50 + 210 * (i % 3), 29 + 143 * (i // 3), PI.open(io.BytesIO(e.read_bytes(a, n))).convert('RGB')))
    return out
def request(e):
    """the last request of a page to the picture function 7632C: (columns, rows, first cell, end of it, step, argument, [(address, length)])"""
    return e.asked[-1]
def cells(e, q):
    """the pictures of a request at the places where the official job puts them: at + column * step"""
    import io
    from PIL import Image as PI
    out = []
    for i, (a, n) in enumerate(q[6]):
        if a: out.append((q[2][0] + i % q[0] * q[4][0], q[2][1] + i // q[0] * q[4][1], PI.open(io.BytesIO(e.read_bytes(a, n))).convert('RGB')))
    return out
def page(e, draw=True):
    """official draw function of the page; returns the request for sample pictures that reaches 7632C"""
    clear(e); e.asked = []
    def f(m):
        r = m.r[0]; h = lambda o: m.r32(r + o); xy = lambda v: (v & 0xFFFF, v >> 16); c, l = h(4) & 255, h(4) >> 8 & 255; p = h(8)
        m.asked.append((c, l, xy(h(12)), xy(h(16)), xy(h(20)), h(24), [(m.r32(p + 8 * i), m.r32(p + 8 * i + 4)) for i in range(c * l)], h(0)))
    e.code_hooks[0x7632C] = f
    e.call(0x169374, PAGE, 0)
    del e.code_hooks[0x7632C]
    return e.asked[-1] if e.asked else None

if __name__ == '__main__':
    import time
    t = time.time(); e = new(); print('start %.1fs' % (time.time() - t), 'language', e.lid)
    print('count', e.r32(PAGE + 0x40C), 'items', [hex(e.r32(PAGE + 8 + 4 * i)) for i in range(7)])
    for s in range(6): print('char table of style', s, hex(e.r32(0xC1414B98 + 4 * s)))
    print('glyph base %x count %d' % (e.r32(0xC150B284), e.r32(0xC150B29C)), 'strings %x count %d' % (e.r32(0xC150B298), e.r32(0xC150B2A4)))
    print('LANG at', e.read_bytes(0x5DE4C400 + 0x3F0, 0x60))
    for i in range(5):
        a = e.r32(PAGE + 8 + 4 * i); print(i, hex(a), e.read_bytes(a, 0xAC).hex())
