"""pictures of everything that says "not now": python tests/hints.py CHS|ENG|CHT"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
L = sys.argv[1]
from pump import *
from PIL import Image
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")].replace("P('CHS')", "P('%s')" % L)
sys.argv = ['x', 'hints']; exec(compile(src, 'rv', 'exec'))
im = []; g = lambda: im.append(s.shot(None).convert('RGB').resize((720, 480)))
HDR, FREE, FORMAT, SIZE = 0xC140112D, 0xC14010E4, 0xC1401190, 0xC140113D
S2, SF = 0x58000321, 0x5807A021                                      # 2 in 1 on; filters on
def tab(x): s.swipedown(); s.tick(); s.ptap(x, 30); s.tick(100, 2); g(); ck(s.page() == 0x4000, 'tab open')
hdr0, kb0 = e.r8(HDR), e.r32(FREE); print('  HDR byte', hex(hdr0), 'free KB', kb0)
def state(hdr=0, kb=60000000, setup=S2):
    fresh(); e.w8(HDR, 0x31 if hdr else hdr0); e.w32(FREE, kb); e.w32(SETUP, setup); s.tick(100, 3)
state(hdr=1); g(); tab(170); tab_two = s.page()
state(kb=60000); g(); tab(170)
state(hdr=1, setup=SF); g(); tab(270)
state(hdr=1, setup=0x58000021); tab(80)
state(kb=60000, setup=S2 | SF); g()
o = Image.new('RGB', (1460, 10 + 485 * ((len(im) + 1) // 2)), (60, 60, 60)); [o.paste(x, (10 + 725 * (i % 2), 10 + 485 * (i // 2))) for i, x in enumerate(im)]; o.save('work/test/hints_%s.png' % L)
print('RESULT', L, 'FAIL %d' % bad if bad else 'all ok')
