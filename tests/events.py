"""every key, dial, touch and internal event of the photo screen: official program, the whole module without a roll (must be the same), with a roll (nothing leads out)
python tests/events.py PART PARTS"""
import struct
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from modscr import *
I, N = int(sys.argv[1]), int(sys.argv[2]); bad = 0
def chk(ok, *w):
    global bad
    print('  ok  ' if ok else '  FAIL', *w, flush=True); bad += not ok
s = Mod('CHS'); e = s.e; S = 0xC151475C; LV = 0xC09B8088
def ready():
    for a, v in ((0xC15147B4, 0), (0xC15147B8, 0), (0xC15147C0, 0), (0xC09C306C, 1), (0xC09B84E0, 1), (0xC09B7EE4, 1), (S, 0), (S + 0xB0, 0), (0xC1424AF0 + 0xC, 500), (0xC14010D0, 1)): e.w32(a, v)
    e.w8(0xC09B7EE4 + 5, 1); e.w32(0xC09B7EE4 + 0x18, 1); e.w8(S + 0x22, 0); e.w8(0xC1514787, 0); e.w32(CTX + 0x184, LV); e.w32(CTX + 0x180, 0xFFFFFFFF)
ready(); s.slot = 2
for a, n in ((0x12E4EC, 'SHOT?'), (0x15EC04, 'SHOT!'), (0x13D734, 'MOVIE'), (0x15EDE8, 'LVSTOP'), (0x7D14C, 'press job'), (0x7D09C, 'half job'), (0x7D0FC, 'half off job'), (0x7D198, 'press off job'), (0x130684, 'tap'), (0x12ADB0, 'magnifier')):
    e.code_hooks[a] = (lambda n: lambda m: s.log.append((n,)))(n)
SNAP = {p: bytes(g) for p, g in e.pages.items()}; HEAP = e.heap
PT = [q for q in s.o.patches if q[0] < 0x200000 or q[0] in (0x5A4B8, 0x5A530, 0x37788)]
def back():
    for p, g in e.pages.items():
        b = SNAP.get(p, bytes(4096))
        if g != b: g[:] = b
    e.heap = HEAP; s.slot = 2; s.jobs.clear(); s.store.clear(); s.log.clear()
def hooks(on):
    for at, old, op, to in s.o.patches:
        w = old if not on else op | (to - at - 8) >> 2 & 0xFFFFFF
        for v in (0, 0x40000000, 0xC0000000): e.w32(v | at, w)
    e.dcache.clear()
def go(mode, seq, pre=None, roll=0, tick=0):
    back(); hooks(mode != 'official')
    if mode == 'roll': e.w32(ROLL, roll or 0x52 << 24 | 36 << 16 | 3 << 8 | 1 << 6 | 8 | 1)
    if pre: pre()
    if tick: s.tick()
    out = []
    for i, x, y, d in seq:
        try: l = s.evd(i, d) if d is not None else s.ev(i, x, y)
        except Exception as q: l = [('STOP', repr(q)[:80])]
        for t in l:
            t = ' '.join(str(v) for v in t)
            if not out or out[-1] != t: out.append(t)
    return dict(req=e.r32(S), page=e.r32(CTX + 0x184), log=out, roll=e.r32(ROLL), hist=e.r32(0xC142459C), st=e.r32(S + 0x6C))
K = lambda i, d=None: (i, None, None, d); T = lambda i, x, y: (i, x, y, None)
def two(x, y): return [T(0x400D0, x, y), T(0x400D1, x, y), T(0x400D0, x, y), T(0x400D2, x, y), T(0x400D1, x, y)]
C = [('playback', [K(0x10050)]), ('REC short', [K(0x10040), K(0x10041)]), ('REC held', [K(0x10040), K(0x10042)]), ('half press, off', [K(0x10030), K(0x10031)]), ('half + full press + off', [K(0x10030), K(3, 1), K(0x10032), K(0x10033), K(0x10031)]),
     ('Q', [K(0x10054), K(0x10055)]), ('10080', [K(0x10080)]), ('100A1', [K(0x100A1)]), ('10090', [K(0x10090)]), ('100A0', [K(0x100A0)]), ('swipe right', [T(0x400D0, 300, 240), T(0x400D9, 500, 240), T(0x400D1, 500, 240)]),
     ('swipe left', [T(0x400D0, 500, 240), T(0x400D8, 300, 240), T(0x400D1, 300, 240)]), ('flick up', [T(0x400D0, 300, 340), T(0x400D6, 300, 140), T(0x400D1, 300, 140)]), ('tap', [T(0x400D0, 360, 240), T(0x400D1, 360, 240)]),
     ('tap on the shutter sign', [T(0x400D0, 675, 250), T(0x400D1, 675, 250)]), ('tap on F', [T(0x400D0, 50, 115), T(0x400D1, 50, 115)]), ('tap on ISO', [T(0x400D0, 100, 20), T(0x400D1, 100, 20)]), ('tap below', [T(0x400D0, 100, 460), T(0x400D1, 100, 460)]), ('double tap', two(360, 240)),
     ('held', [T(0x400D0, 360, 240), T(0x400D5, 360, 240), T(0x400D1, 360, 240)]), ('drag', [T(0x400D0, 360, 240), T(0x400D3, 380, 250), T(0x400D3, 420, 260), T(0x400D1, 420, 260)])]
C += [('command dial %d' % d, [K(0x200C1, d)]) for d in (1, -1)] + [('mode dial', [K(0x200C0, 2)])] + [('internal %x' % i, [K(i, 0)]) for i in (1, 2, 3, 4, 5, 6, 0xE, 0xF, 0x10, 0x29, 0x2F, 0x31, 0x32, 0x39, 0x3A, 0x3C, 0x3D, 0x3E, 0x3F, 0x45)] + [('timer %x' % d, [K(0x62, d)]) for d in (0x2C0, 0x44D)]
n = same = 0
for k, (name, seq) in enumerate(C):
    if k % N != I: continue
    a, b, c = go('official', seq), go('module', seq), go('roll', seq); n += 1; same += a == b
    if a != b: chk(False, name, 'official', a, 'module without a roll', b)
    lead = [x for x in c['log'] if x.startswith(('OPEN', 'SETPROP', 'MOVIE', 'LVSTOP', 'STOP'))]
    print('%-26s official: page %-5s %s\n%26s in a roll: page %-5s %s | roll %x, history %d' % (name, hex(e.im.u32(a['page'])) if a['page'] != LV else '-', '; '.join(a['log'])[:200], '', 'LEFT' if c['page'] != LV else '-', '; '.join(c['log'])[:200], c['roll'], c['hist']))
    chk(c['page'] == LV and not lead and c['roll'] >> 24 == 0x52, name, 'does not lead out of the roll', lead)
chk(same == n, 'without a roll the photo screen does the same as the official program: %d of %d sequences' % (same, n))
if I == 0:
    F = [K(0x10030), K(3, 1), K(0x10032), K(0x10033), K(0x10031)]; R = lambda taken, st: 0x52 << 24 | 36 << 16 | taken << 8 | 1 << 6 | 8 | st
    for name, w, shot, pre in (('READY', R(3, 1), 1, None), ('EXPOSED', R(4, 2), 0, None), ('FULL', R(36, 3), 0, None), ('dial on a scene', R(3, 1), 0, lambda: setattr(s, 'slot', 6)), ('dial on S', R(3, 1), 1, lambda: setattr(s, 'slot', 3)), ('RAW only', R(3, 1), 0, lambda: e.w8(FORMAT, 1)), ('card full', R(3, 1), 0, lambda: e.w32(0xC1424AFC, 0))):
        c = go('roll', F, pre, w); chk(('SHOT!' in c['log']) == bool(shot) and c['roll'] == w, name, 'photo' if shot else 'refused', c['log'])
    c = go('roll', [K(0x200C1, 1)] + F, None, R(4, 2)); chk('SHOT!' in c['log'] and c['roll'] == R(4, 1), 'wound on, then a photo')
print('RESULT events %d/%d' % (I + 1, N), 'FAIL %d' % bad if bad else 'all ok')
