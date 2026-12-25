"""a finger that swipes over one of our buttons or slides off it does not press it; a tap that trembles a little still does.  python tests/swipes.py CHS|ENG"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
exec(open('tests/base2.py', encoding='utf-8').read())
D0, D1, D3, D5 = 0x400D0, 0x400D1, 0x400D3, 0x400D5; s = Q(sys.argv[1]); e = s.e; bad = 0
def say(ok, *t):
    global bad; bad += not ok; print('  ok  ' if ok else '  FAIL', *t, flush=True)
W = lambda: (s.rw()['state'], s.page(), hex(e.r32(0xC141107C)), s.var('asking'), s.var('tab'))
def go(x0, y0, x1, y1, flick=None, slow=0, wrong=0):
    """official order: press, 400D3 for every report that has gone on, flick (only if the end was quick), release"""
    s.tick(100, 7); s.t(D0, x0, y0); n = 12 if slow else 4
    for k in range(1, n + 1): s.now += 60 if slow else 25; s.t(D3, x0 + (x1 - x0) * k // n, y0 + (y1 - y0) * k // n)
    if flick: s.t(flick, x1, y1); s.now += 20
    s.t(D1, *((x0, y0) if wrong else (x1, y1))); s.tick(100, 2)
def page(tab, two=0):
    s.fresh(two=two) if tab < 3 else s.fresh(word(20, 1)); s.tick(100, 7)
    if tab < 3: s.down(); s.setvar('tab', tab); s.tick(100, 7)
    if tab == 3: s.pdouble(500, 200); s.tick(100, 7)
for tab, x, y, what in ((0, 360, 400, 'START'), (1, 360, 400, 'switch on 2 in 1'), (2, 360, 400, 'middle of the effects'), (3, 520, 330, 'cancel the roll')):
    for n, a in (('flick left', (x, y, x - 150, y, 0x400D8)), ('flick right', (x, y, x + 150, y, 0x400D9)), ('slides off, wrong place in the release', (x, y, x, y - 150, None, 1, 1)), ('slides along the button', (x, y, x - 120, y, None, 1))):
        page(tab); b = W(); go(*a); say(W() == b, what, '|', n, b, W())
for tab, x, y, what in ((0, 360, 400, 'START'), (1, 360, 400, 'switch on 2 in 1')):
    for dx, dy in ((0, 0), (12, 8), (-20, 15)):
        page(tab); b = W(); go(x, y, x + dx, y + dy, None, 1) if dx else s.ptap(x, y); say(W() != b, what, '| tap that trembles by', (dx, dy), W())
page(0); b = W(); go(360, 400, 360, 200, 0x400D6); say(s.page() == 0 and s.rw()['state'] == 'OFF', 'swipe up from the button: back to the photo screen, no roll', W())
s.fresh(); s.tick(100, 7); go(360, 100, 360, 300, 0x400D7); say(s.page() == 0x4000, 'swipe down on the photo screen: our page', W())
print('RESULT swipes', sys.argv[1], 'FAIL %d' % bad if bad else 'all ok')
