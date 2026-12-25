"""the touch events that the official driver really produces (ev_driver.py -> data/touch_events.json), played into the message pump: quick taps on the roll screen, swipes over the wide
button, double tap on STOP, contact sheet with a full card.   python tests/realtouch.py taps|swipes|stop"""
import json; import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
exec(open('tests/base2.py', encoding='utf-8').read())
G = json.load(open('data/touch_events.json')); s = Q('CHS'); e = s.e; bad = 0; W = sys.argv[1]
def say(ok, *t):
    global bad; bad += not ok; print('  ok  ' if ok else '  FAIL', *t, flush=True)
def su(): return e.r32(SETUP) & 0xFFFFFF
def play(g, between=None):
    t0 = s.now + 700
    for k, (t, ev, n, x, y) in enumerate(G[g]):
        s.now = t0 + t; s.t(ev, x, y)
        if between: between(k, ev)
if W == 'taps':
    for g in [k for k in G if 'taps' in k and ('500,300' in k or '620,250' in k or '200,300' in k)]:
        s.fresh(word(20, 1)); s.tick(100, 3); play(g); say(s.rw()['state'] == 'READY', g, '| roll', s.rw()['state'], 'question', s.var('asking'))
    for name, x, y, want in (('go on', 200, 300, 'READY'), ('cancel', 500, 300, 'OFF')):
        s.fresh(word(20, 1)); s.tick(100, 3); s.setvar('asking', 1); play('two taps 200,300 every 180 ms' if name == 'go on' else [k for k in G if k.startswith('three taps 500,300')][0])
        say(s.rw()['state'] == want and not s.var('asking'), 'quick taps on "%s": roll' % name, s.rw()['state'], 'question', s.var('asking'))
        s.fresh(word(20, 1)); s.tick(100, 3); play('two taps 200,300 every 180 ms'); s.now += 900; s.ptap(x, y); say(s.rw()['state'] == want and not s.var('asking'), 'double tap, then calmly "%s": roll' % name, s.rw()['state'])
if W == 'swipes':
    for tab in (0, 1, 2):
        for g in [k for k in G if k.startswith('swipe') or 'tap 360,400' in k]:
            e.w32(ROLL, word(36, 0) if tab == 0 else 0); e.w32(SETUP, TWO); e.call(0x14930C, CTX, 0); s.ready(); e.w8(0xC09B7EE8, 1); s.tick(); s.swipedown(); s.setvar('tab', tab); assert s.page() == 0x4000
            play(g); r = s.rw()['state'] if tab == 0 else 'READY'; did = r == 'READY' if tab == 0 else bool((su() ^ TWO) & 0x100) if tab == 1 else s.page() == 0
            up = 'swipe up' in g and 'out after' not in g; act = 'tap' in g
            say(did == act if not (tab == 2 and up) else s.page() == 0, 'tab', tab, g, '-> page %x' % s.page(), 'acts' if did else 'nothing'); up and say(s.page() == 0, '    and the page is closed')
if W == 'stop':
    for g in ('two taps 300,350 every 300 ms', 'two taps 560,350 every 300 ms'):
        e.w32(ROLL, word(36, 0)); e.call(0x14930C, CTX, 0x4001); s.setsheet(1, 5, 36, 0, 0); s.now += 700; s.tick(1); st = []
        def b(k, ev):
            if k == 1: st.append(s.sheet()[4]); s.setsheet(0, 5, 36, 0, 1); s.tick(1)
        play(g, b); say(s.page() == 0x4001 and st == [1], g, 'stop asked', st, 'page %x' % s.page())
    for free, state in ((20000, 3), (900000, 3), (20000, 0)):
        e.w32(ROLL, word(36, 0)); e.w32(0xC14010E4, free); e.call(0x14930C, CTX, 0x4001); s.setsheet(state, 0, 36, 0, 0); s.now += 700; s.tick(100, 3); s.pic('sheet_%d_%d' % (free, state))
print('RESULT realtouch', W, 'FAIL %d' % bad if bad else 'all ok')
