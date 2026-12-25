"""events of the real touch driver and touch task for some gestures -> data/touch_events.json"""
import json; import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from touchsim import *
def run(rep, t0=1000.0):
    s = Sim(); s.out.clear()
    for t, f1, f2 in rep: s.report(t0 + t, f1, f2)
    s.until(t0 + rep[-1][0] + 700); return [(round(o[0] - t0), o[1], o[2], o[3], o[4]) for o in s.out]
def tap(t, x, y, n=60): return [(t, (1, x, y), None)] + [(t + k, (2, x, y), None) for k in range(10, n, 10)] + [(t + n, (3, x, y), None)]
def slide(x0, y0, x1, y1, ms, rest=0, stay=0):
    n = max(2, ms // 10); r = [(0, (1, x0, y0), None)] + [(10 * k, (2, x0, y0), None) for k in range(1, rest // 10)]
    r += [(rest + 10 * k, (2, x0 + (x1 - x0) * k // n, y0 + (y1 - y0) * k // n), None) for k in range(1, n)]
    r += [(rest + ms + 10 * k, (2, x1, y1), None) for k in range(stay // 10)]
    return r + [(rest + ms + stay, (3, x1, y1), None)]
G = {}
for x, y in ((500, 300), (620, 250), (200, 300)):
    for p in (120, 150, 200, 300, 400, 450):
        r = []; [r.extend(tap(k * p, x, y)) for k in range(3)]; G['three taps %d,%d every %d ms' % (x, y, p)] = run(r)
r = []; [r.extend(tap(k * 180, 500, 300)) for k in range(4)]; G['four taps 500,300 every 180 ms'] = run(r)
r = []; [r.extend(tap(k * 180, 200, 300)) for k in range(2)]; G['two taps 200,300 every 180 ms'] = run(r)
r = []; [r.extend(tap(k * 300, 300, 350)) for k in range(2)]; G['two taps 300,350 every 300 ms'] = run(r)
r = []; [r.extend(tap(k * 300, 560, 350)) for k in range(2)]; G['two taps 560,350 every 300 ms'] = run(r)
for n, a in (('fast left', (560, 400, 160, 400, 150)), ('slow left', (560, 400, 160, 400, 500)), ('very slow left', (560, 400, 160, 400, 1200)), ('right', (160, 400, 560, 400, 200)), ('short left', (400, 400, 330, 400, 80)), ('left at 30 deg', (560, 440, 160, 370, 200)),
             ('left at y 420 with rest', (560, 420, 160, 420, 300, 400)), ('up and out after rest', (360, 420, 360, 180, 600, 400, 100)), ('shaky tap', (360, 400, 372, 408, 90)), ('shaky long tap', (360, 400, 380, 385, 250)), ('swipe up', (360, 400, 360, 100, 200)), ('swipe up from START', (360, 460, 360, 300, 150))):
    G['swipe ' + n] = run(slide(*a))
G['tap 360,400'] = run(tap(0, 360, 400)); G['long tap 360,400'] = run(tap(0, 360, 400, 700))
json.dump(G, open('data/touch_events.json', 'w'))
for k, v in G.items(): print(k, [(a, hex(b)[-2:], d, e) for a, b, c, d, e in v][:22], len(v))
