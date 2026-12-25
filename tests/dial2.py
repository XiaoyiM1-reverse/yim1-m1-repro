"""dial between photo modes in a roll: why does the official page do less than without one?  compares the ways through the official code"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from pump import *
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")]
sys.argv = ['x', 'dial2']; exec(compile(src, 'rv', 'exec'))
def way(roll, a, b):
    fresh(word(3, 1) if roll else 0); s.slot = a; e.w32(0xC09C3038, a); st = {k: v for k, v in s.state().items() if k not in ('draws',)}; T = []; on = [0]
    s.slot = b; e.trace_pc = lambda pc: T.append(pc); l = names(s.pump(0x200C0, b)); e.trace_pc = None; return T, l, st
n, l0, s0 = way(0, 1, 2); r, l1, s1 = way(1, 1, 2); print('no roll', len(n), l0, s0); print('roll   ', len(r), l1, s1)
mod = lambda x: 0x15D0000 <= x < 0x16D8000 or 0x40A28 <= x < 0x40A48
A = [x for x in n if not mod(x)]; B = [x for x in r if not mod(x)]
i = next((i for i, (x, y) in enumerate(zip(A, B)) if x != y), None); print('first difference after', i, 'steps:', [hex(x) for x in A[i - 6:i + 4]], '|', [hex(x) for x in B[i - 6:i + 4]])
