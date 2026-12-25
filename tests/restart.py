"""own colours after switching off and on"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from modscr import *
s = Mod('CHS'); e = s.e; S = s.S
P = lambda v: hex(e.r32(0xC150B9EC + 4 * v))
for i in (0x1A00, 0): e.call(0x14930C, CTX, i); s.run()
print('start      ', P(0xDC), P(0xDD), P(0xF3))
s.swipe(360, 120, 360, 360); s.tick(); print('own page   ', P(0xDC), P(0xDD), P(0xF3)); s.tap(360, 400); s.tick()
for k in range(0xDC, 0x100): e.w32(0xC150B9EC + 4 * k, e.r32(0xC150B9EC + 4 * 0xF3))
print('after off  ', P(0xDC), P(0xDD), P(0xF3))
n = []; e.code_hooks[0x524A4] = lambda m: n.append((m.r[0], hex(m.r[1])))
s.now = 300; s.draw(0x12A3EC, 0xF); print('official   ', P(0xDC), len(n)); s.tick(); print('tick 1     ', P(0xDC), P(0xDD), len(n), s.log); s.tick(); print('tick 2     ', P(0xDC), len(n), s.log)
