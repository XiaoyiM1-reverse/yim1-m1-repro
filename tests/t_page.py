"""colour mode page drawn by the official code after look_install():  python tests/t_page.py CHS|CHT|ENG|..."""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from tap import *
import numpy as np
code = sys.argv[1]; full = code in ('CHS', 'CHT', 'ENG')
e = new(code); base = e.copy()                                        # camera without the module
o = put(e); drawn_texts(e); install(e); LOOKCAT = {n: z for a, z, t, n in o.map if n.startswith('look_jpeg')}
print('language', code, 'dropped lines', len(e.dropped), 'buttons', [hex(e.r32(PAGE + 8 + 4 * i)) for i in range(5, 5 + NL)], 'count', e.r32(PAGE + 0x40C))
for p in look_patches(o): assert e.r32(p[0]) == word(p), hex(p[0])
bad = 0
own = np.zeros((480, 720), bool); RED = (200, 40, 70)
for v in OURS: x, y = CELL[v]; own[y - 73:y + 74, x - 110:x + 111] = True
def frame(p):
    """which cells have the red frame (by stored value, ours from 6 on)"""
    out = []
    for v, (x, y) in CELL.items():
        r = p[y - 66, x - 90:x + 90].reshape(-1, 3).astype(int); out += [v] if (abs(r - r[0]).max() < 3 and r[0][0] > 150 and r[0][1] < 90) else []
    return out
for v, on in [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)] * full + [(0, v) for v in OURS] + [(3, 6)] * full + [(0, 'other')]:
    for m in (e, base): setval(m, 0x69, v)
    e.w32(WORD, ONS.get(on, 0x12345678 if on else 0))
    for m in (e, base):
        for i in range(m.r32(PAGE + 0x40C)): m.w32(m.r32(PAGE + 8 + 4 * i) + 4, 0)          # nothing chosen, as after leaving the page
    e.texts.clear(); q = page(e); q0 = page(base)
    A, B = np.asarray(shot(e, cells(e, q))), np.asarray(shot(base, cells(base, q0)))
    if (v, on) == (0, 0): plain = {}
    fr, want = frame(A), [on if on in OURS and not v else v]
    mine = [(o.sym['look_jpeg%d' % i], LOOKCAT['look_jpeg%d' % i]) for i in range(NL)] + [(0, 0)] * (4 - NL)
    ok = [q[:6] == q0[:6] and q[7] == q0[7] and q[6][:5] == q0[6][:5], q[6][5:] == mine, fr == want, frame(B) == [v]]
    d = (A != B).any(2)
    if want[0] in OURS: x, y = CELL[0]; d[y - 67:y + 68, x - 100:x + 101] = False      # the cell of Standard has lost its frame: looked at by frame()
    std = int(d[~own].sum()); bad += not all(ok) or std > 0
    print('value', v, 'word', on, 'request', q[:6], 'ok', ok, 'frame at', fr, 'texts', [hex(t) for t in e.texts], 'pixels different from the camera without module: our cells', int(d[own].sum()), 'elsewhere', std)
    if full or on == 7: from PIL import Image; Image.fromarray(A).save('work/test/page_%s_%d%s.png' % (code, v, on))
print('wrong', bad)
