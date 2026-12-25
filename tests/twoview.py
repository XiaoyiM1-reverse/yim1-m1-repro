"""pictures of the 2-in-1 tab, the sign on the photo screen and the page of a finished roll: python tests/twoview.py CHS|ENG"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
L = sys.argv[1]
from pump import *
from PIL import Image
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")].replace("P('CHS')", "P('%s')" % L)
sys.argv = ['x', 'two']; exec(compile(src, 'rv', 'exec'))
im = []; g = lambda: im.append(s.shot(None).convert('RGB').resize((720, 480)))
fresh(); s.swipedown(); s.tick(); s.ptap(170, 30); s.tick(); g(); ck(s.page() == 0x4000, 'tab open')
s.ptap(360, 400); s.work(); s.tick(100, 3); g(); ck(s.page() == 0 and e.r32(SETUP) & 0x100, 'switched on, photo screen', hex(e.r32(SETUP)))
s.swipedown(); s.tick(); s.ptap(360, 400); s.tick(100, 2); ck(not e.r32(SETUP) & 0x100, 'switched off')
fresh(word(36, 3)); s.tick(100, 3); g(); ck(s.page() == 0x4001, 'finished'); s.ptap(478, 246); s.tick(100, 2); g(); print('   jobs', [hex(j[0]) for j in s.jobs])
o = Image.new('RGB', (1460, 980), (60, 60, 60)); [o.paste(x, (10 + 725 * (i % 2), 10 + 485 * (i // 2))) for i, x in enumerate(im)]; o.save('work/test/twoview_%s.png' % L)
print('RESULT', L, 'FAIL %d' % bad if bad else 'all ok')
