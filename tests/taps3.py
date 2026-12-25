"""three to five quick taps on the roll screen: at most the question opens, the roll goes on.  python tests/taps3.py CHS|ENG"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
exec(open('tests/base2.py', encoding='utf-8').read())
D0, D1, D2 = 0x400D0, 0x400D1, 0x400D2; s = Q(sys.argv[1]); bad = 0
def say(ok, *t):
    global bad; bad += not ok; print('  ok  ' if ok else '  FAIL', *t, flush=True)
def quick(x, y, n, gap=120):
    for k in range(n):
        s.t(D0, x, y); s.now += 40
        if k % 2: s.t(D2, x, y)
        s.t(D1, x, y); s.now += gap - 40
def on(): return s.rw()['state'] == 'READY' and s.rw()['taken'] == 20
part = sys.argv[2] if len(sys.argv) > 2 else '345q'      # parts for running side by side
for n in [int(c) for c in part if c.isdigit()]:
    for x, y in ((500, 300), (200, 300), (360, 120), (620, 250)):
        s.fresh(word(20, 1)); s.tick(100, 3); quick(x, y, n); s.tick(100, 3); say(on(), n, 'quick taps at', (x, y), 'state', s.rw()['state'], 'taken', s.rw()['taken'], 'question', s.var('asking'), 'page %x' % s.page())
if 'q' in part:
    s.fresh(word(20, 1)); s.tick(100, 3); quick(500, 300, 2); s.tick(100, 7); say(on() and s.var('asking') == 1, 'double tap: question'); quick(500, 300, 1); s.tick(100, 3); say(s.rw()['state'] == 'OFF', 'then one tap on "cancel" ends the roll', s.rw()['state'])
    s.fresh(word(20, 1)); s.tick(100, 3); quick(500, 300, 2); s.tick(100, 7); quick(200, 300, 1); s.tick(100, 3); say(on() and not s.var('asking'), 'double tap, then one on "go on": the roll goes on')
print('RESULT taps3', sys.argv[1], part, 'FAIL %d' % bad if bad else 'all ok')
