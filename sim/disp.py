"""the module in the screen emulator, with the official screen task functions 5A484/5A378 and the display buffers modelled"""
import json, struct, time
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from lvlib import *
import build_module; MODB, _O = build_module.cached(); SYM = _O.sym
SW, OFF, LOW = 0xC1411084, 0x46464F4C, 0x015DA000
REQ = 0xC1417DCC; MASK = 0xC1417DC8
def bl(a, t, op=0xEB): return op << 24 | ((t - a - 8) >> 2) & 0xFFFFFF
UIHOOKS = ((0x12A324, 0xEBFFFBF9, 'bar_v', 0xEB), (0x12C9C4, 0xEBFFF251, 'bar_v', 0xEB), (0x1320C0, 0xEBFFF96F, 'tap_v', 0xEB))
def fresh(ours=True, hooks=UIHOOKS):
    e = new()
    if ours:
        for v in (0, 0x40000000, 0xC0000000): e.write_bytes(v | LOW, MODB)
        for a, old, n, op in hooks:
            assert e.r32(a) == old, hex(a); e.w32(a, bl(a, SYM[n], op))
        if hasattr(e, 'dcache'): e.dcache.clear()
    def sem(m): m.r[0] = 0; return True
    for a in (0x198D44, 0x198ECC): e.hooks[a] = sem
    e.copies = []
    def dma(m):                                                                  # 1AFC4(dst >> 2, src >> 2, bytes): hardware copy; view bits off
        d, s, n = (m.r[0] << 2) & 0x0FFFFFFF, (m.r[1] << 2) & 0x0FFFFFFF, m.r[2] << 2
        e.copies.append((hex(d), hex(s), n)); m.write_bytes(0x40000000 | d, m.read_bytes(0x40000000 | s, n)); m.r[0] = 1; return True
    e.hooks[0x1AFC4] = dma; e.hooks[0x1923E0] = dma
    e.pl = R.planes(e)
    def clr(m):                                                                  # 4A198(value, plane): hardware fill
        p = m.r[1] & 255
        if p in e.pl: m.write_bytes(e.pl[p], bytes([m.r[0] & 255]) * (720 * 480))
        m.r[0] = 0; return True
    e.hooks[0x4A198] = clr
    return e
def task(e, fn, arg, flag=0):
    """what the screen task does with a request {fn, arg, flag}: official 5A484(0)"""
    e.w32(REQ, fn); e.w32(REQ + 4, arg); e.w8(REQ + 8, flag); e.copies.clear(); return e.call(0x5A484, 0)
def layer(e, plane): return e.r8(0xC09B2C40 + plane - 1)
DISP = {0: 0xBBD000 << 2, 1: 0xBEF400 << 2, 2: 0xC21800 << 2, 3: 0xC53C00 << 2}
def display(e, plane): return e.read_bytes(0x40000000 + (DISP[layer(e, plane)] & 0x0FFFFFFF), 720 * 480)
def screen(e, bg=(70, 90, 110)):
    """the picture the hardware shows: display buffers, not the drawing planes"""
    from PIL import Image as PI
    out = [bg] * (720 * 480)
    for p in (4, 3, 2, 1):
        if layer(e, p) > 3: continue
        for i, v in enumerate(display(e, p)):
            c = R.PAL[v]
            if c[3]: out[i] = c[:3]
    im = PI.new('RGB', (720, 480)); im.putdata(out); return im
def cnt(b, x, y, w, h): return sum(b[720 * (y + j) + x + i] not in (0xF9, 0x18, 0xF8) for j in range(h) for i in range(w))
