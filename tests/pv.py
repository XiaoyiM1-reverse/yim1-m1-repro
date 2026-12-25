"""single screens, with 20M and LIVE on: python tests/pv.py CHS|ENG -> work/test/pv_LANG_*.png"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
L = sys.argv[1]
from pump import *
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")].replace("P('CHS')", "P('%s')" % L)
sys.argv = ['x', 'pv']; exec(compile(src, 'rv', 'exec'))
_sv = setvar
def setvar(n, v): _sv(n, v) if n in s.S else None         # an older version has fewer variables
def g(n): s.shot(None).convert('RGB').resize((720, 480)).save('work/test/pv_%s_%s.png' % (L, n)); print('  ', n, hex(s.page()))
def start(setup, roll=0):
    fresh(roll) if roll else fresh(); e.w32(0xC1411084, 0); e.w8(0xC140112D, 0x7F); e.w32(0xC14010E4, 60000000); e.w32(SETUP, setup)
    s.props[2] = 2                                       # 20M
    s.tick(); s.draw(e.r32(0xC09B8088 + 0x41C), 0xF); s.tick(100, 4)                  # the whole photo page again, now with 20M
start(0x58000221); g('photo'); s.swipedown(); s.tick(100, 2); g('roll'); s.ptap(170, 30); s.tick(100, 2); g('two'); s.ptap(270, 30); s.tick(100, 2); g('fx0')
start(0x58000021 | 0x36 << 12); g('photo_fx'); s.swipedown(); s.tick(); s.ptap(270, 30); s.tick(100, 2); g('fx')
start(0x58000321); g('photo_two'); s.swipedown(); s.tick(); s.ptap(170, 30); s.tick(100, 2); g('two_on')
start(0x58000321 | 0x36 << 12); g('photo_both')
print('RESULT', L, 'FAIL %d' % bad if bad else 'all ok')
