"""what the official program does with the live picture when pages open and close, without and with a roll: jobs in order and the state words"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from pump import *
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")]
sys.argv = ['x', 'lvway']; exec(compile(src, 'rv', 'exec'))
def words(): return 'words C09C1C54: ' + ' '.join('%x' % e.r32(0xC09C1C54 + 4 * i) for i in range(8)) + ' | C1514A20: ' + ' '.join('%x' % e.r32(0xC1514A20 + 4 * i) for i in range(6)) + ' | C09C306C %x' % e.r32(0xC09C306C)
def step(what, l): print('%-46s %s' % (what, names(l))); print('      ', words(), '14E780 ->', e.call(0x14E780))
fresh(); step('photo page, no roll', [])
step('swipe down: our page', s.swipedown()); step('  a second later', s.tick(100, 10))
step('START', s.ptap(360, 400)); step('  a second later', s.tick(100, 10))
fresh(); step('photo page, no roll', []); 
l = []; e.call(0x14930C, CTX, 0x1A00); s.run(); l = s.take() if hasattr(s, 'take') else s.tick(1); step('official page 1A00', l); l = s.tick(100, 10); step('  a second later', l); e.call(0x14930C, CTX, 0); s.run(); step('back to the photo page', s.tick(1)); step('  a second later', s.tick(100, 10))
fresh(word(3, 1)); step('photo page, roll', []); e.call(0x14930C, CTX, 0x4001); s.run(); step('page 4001', s.tick(1)); e.call(0x14930C, CTX, 0); s.run(); step('back to the photo page, roll', s.tick(1)); step('  a second later', s.tick(100, 10))
