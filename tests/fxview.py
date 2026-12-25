"""the tab "Filters", its sign on the photo screen and on the screen of a roll, taps, storing, refusals: python tests/fxview.py CHS|ENG|CHT [taps]"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
A0 = list(sys.argv); L = sys.argv[1]; TAPS = 'taps' in sys.argv
from pump import *
from PIL import Image
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")].replace("P('CHS')", "P('%s')" % L)
sys.argv = ['x', 'fx']; exec(compile(src, 'rv', 'exec'))
im = []; g = lambda: im.append(s.shot(None).convert('RGB').resize((720, 480)))
CODE = 0xC140113D; FX = lambda: e.r32(SETUP) >> 12 & 0x7F
def tab(n): s.ptap((74, 170, 270)[n], 30); s.tick()
def openfx():
    s.swipedown(); s.tick(); ck(s.page() == 0x4000, 'page open'); tab(2)
def sheet(name, cols=2):
    o = Image.new('RGB', (cols * 726 + 8, (len(im) + cols - 1) // cols * 486 + 8), (90, 90, 90)); [o.paste(x, (8 + 726 * (i % cols), 8 + 486 * (i // cols))) for i, x in enumerate(im)]; o.save('work/test/%s_%s.png' % (name, L)); im.clear()
fresh(); e.w32(SETUP, 0x58000021); s.tick(100, 2)
if not TAPS:
    openfx(); g(); a = s.shot(None).tobytes()
    s.ptap(590, 112); s.tick(); s.ptap(424, 190); s.tick(); s.ptap(140, 280); s.tick(); s.ptap(360, 280); s.tick(); g(); ck(FX() == 0x36, 'strong grain, leak now and then, halo, old film', hex(FX()))
    w = s.work(); ck(any(x.startswith('save_job') for x in w) and any('8200001B' in x.upper() for x in s.store) and 'COMMIT' in s.store, 'stored', w, s.store[-3:])
    s.ptap(360, 400); s.tick(100, 3); g(); ck(s.page() == 0, 'OK: photo screen with the sign'); with_ = s.shot(None).tobytes()
    e.w32(SETUP, 0x58000021); s.tick(100, 3); without = s.shot(None).tobytes(); ck(with_ != without, 'no effects: no sign')
    e.w32(SETUP, 0x58000021 | 0x36000 | 0x100 | 1 << 9); s.tick(100, 3); g()
    for name, do, undo in (('RAW only', lambda: e.w8(FORMAT, 1), lambda: e.w8(FORMAT, 0)), ('series', lambda: s.props.update({0x64: 1}), lambda: s.props.clear()), ('50 megapixels', lambda: e.w8(CODE, 0x10), lambda: e.w8(CODE, 0xE)), ('movie dial', lambda: setattr(s, 'slot', 5), lambda: setattr(s, 'slot', 1))):
        e.w32(SETUP, 0x58036021); do(); s.tick(100, 3); no = s.shot(None).tobytes()
        if name != 'movie dial':
            v = e.call(s.S['fx_shown']); ck(e.r[0] == 0, name + ': no sign', e.r[0]); s.swipedown(); s.tick(); tab(2); b = s.shot(None).tobytes(); g(); undo(); s.tick(100, 2); ck(s.shot(None).tobytes() != b, name + ': the hint goes when it is over'); s.ptap(360, 400); s.tick(100, 2); e.call(s.S['fx_shown']); ck(e.r[0] == 1, 'sign again', e.r[0])
        else: e.call(s.S['fx_shown']); ck(e.r[0] == 0, name + ': no sign'); undo(); s.tick(100, 2)
    sheet('fxview')
    for date in (0, 4):
        for up in (0, 1):
            fresh((word(3, 1) | date | up << 4)); e.w32(SETUP, 0x58036021); s.tick(100, 3); g()
    sheet('fxroll')
    for v in (0x7F, 0x4F, 0x0C, 0x03): fresh(); e.w32(SETUP, 0x58000021 | v << 12); s.tick(100, 2); openfx(); g(); ck(s.page() == 0x4000, 'odd values are drawn', hex(v))
    s.ptap(256, 112); s.tick(); ck(FX() == 0, 'grain off', hex(FX())); sheet('fxodd')
else:
    openfx(); n = bad0 = 0; want = {}                                                                   # every tap place on a grid does what the drawing says
    for i, x0 in enumerate((172, 340, 508)):
        x1 = (340, 508, 696)[i]; want[(x0, 72, x1, 152)] = ('g', i); want[(x0, 152, x1, 234)] = ('l', i)
    for i, (x0, x1) in enumerate(((24, 254), (254, 466), (466, 696))): want[(x0, 238, x1, 322)] = ('b', i)
    K = int(next((a[5:] for a in A0 if a.startswith('part=')), 0)); N = int(next((a[2:] for a in A0 if a.startswith('n=')), 1))
    for y in list(range(66, 350, 9))[K::N]:
        for x in range(4, 720, 47):
            z = [v for (a, b, c, d), v in want.items() if a <= x < c and b <= y < d]; e.w32(SETUP, 0x58000021 | 0x05 << 12); s.ptap(x, y); f = FX(); k = 5
            if z: t, i = z[0]; k = (k & ~3 | i) if t == 'g' else (k & ~12 | i << 2) if t == 'l' else k ^ (16 << i)
            n += 1; bad0 += f != k or s.page() != 0x4000
            if f != k: print('   at', x, y, 'is', hex(f), 'want', hex(k))
    ck(not bad0, 'taps on a grid', n, 'wrong', bad0)
    for x in range(30, 350, 16) if not K else (): fresh(); s.swipedown(); s.tick(); s.ptap(x, 30); ck(var('tab') == (0 if x < 119 else 1 if x < 219 else 2), 'tab at', x, var('tab')) if x % 48 == 30 else None
    fresh(); openfx(); s.ptap(560, 30); ck(s.page() == 0x4000 and 'job_last' not in [k for k, v in s.S.items() if v in [j[0] for j in s.jobs]], 'where the list of the last roll is on the first tab: nothing here'); s.ptap(670, 30); s.tick(); ck(s.page() == 0, 'cross closes')
    openfx(); s.ptap(360, 400); s.tick(); s.swipedown(); s.tick(); ck(var('tab') == 2, 'opens where it was left')
    for ev in (0x10030, 0x10054): fresh(); openfx(); s.pump(ev); s.tick(); ck(s.page() == 0, 'half press or Q closes', hex(ev))
print('RESULT', L, 'taps' if TAPS else 'view', 'FAIL %d' % bad if bad else 'all ok')
