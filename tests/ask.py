import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from pump import *
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")]
sys.argv = ['x', 'ask']; exec(compile(src, 'rv', 'exec'))
var = lambda n: e.r32(s.S[n] & 0x0FFFFFFF | 0x40000000)
im = []
def g(n): im.append(s.shot(None).convert('RGB').resize((480, 320))); print('  ', n, 'page', hex(s.page()), 'asking', var('asking'), 'boxed', var('boxed'), 'SHOOTING', not e.r8(0xC09B7EE8), s.rw()['state'], flush=True)
fresh(word(12, 1)); s.tick(100, 3); g('roll')
s.pdouble(450, 300); g('double, at once'); s.tick(); g('one tick'); s.tick(100, 5); g('six ticks'); s.ptap(230, 310); g('go on'); s.tick(); g('go on, tick')
s.pdouble(450, 300); s.tick(); g('again'); s.ptap(480, 310); s.tick(100, 2); g('cancelled')
from PIL import Image
o = Image.new('RGB', (4 * 486, 2 * 326), (90, 90, 90)); [o.paste(x, (486 * (k % 4), 326 * (k // 4))) for k, x in enumerate(im)]; o.save('work/test/ask.png')
