"""the mode dial is turned while a photo is on its way (exposure, processing, review picture), without and with a roll: does the mark that locks the shutter go away again?
python tests/dial3.py"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")]
sys.argv = ['x', 'va']; exec(compile(src, 'rv', 'exec'))
Q = lambda *a: struct.pack('<4I', *(list(a) + [0] * (4 - len(a))))
def st(): return 'mark %d EE4 %d EE8 %d under way %d page %x %s' % (e.r8(0xC14255B8), e.r32(0xC09B7EE4), e.r8(0xC09B7EE8), e.r8(0xC09C3054), s.page(), s.rw()['state'])
def press():
    l = names(s.pump(0x10030)) + names(s.pump(3, one)) + names(s.pump(0x10032)); l += names(s.pump(0x10033)) + names(s.pump(0x10031)); return 'photo' if 'JOB 7d650' in l else 'NO PHOTO'
STEPS = [('5 {1}', lambda: s.pump(5, one)), ('3 {4}', lambda: s.pump(3, Q(4))), ('4 {}', lambda: s.pump(4, Q(0))), ('5 {4}', lambda: s.pump(5, Q(4))), ('5 {3}', lambda: s.pump(5, Q(3))), ('stored', lambda: s.closed(50 + K[0], 1)), ('5 {0}', lambda: s.pump(5, Q(0)))]
K = [0]
def go(f):
    """one message, then the messages the page itself has posted, as the real queue does; returns the log"""
    s.log.clear(); f(); L = list(s.log); todo = [x for x in L if x[0] == 'POST']; n = 0
    while todo and n < 8:
        n += 1; _, ev, par = todo.pop(0); s.log.clear(); s.pump(int(ev, 16), int(par, 16)); l = list(s.log); L += [('<%s %s>' % (ev, par),)] + l; todo += [x for x in l if x[0] == 'POST']
    s.log.clear(); return names(L)
for roll in (0, 1):
    for at in range(-1, len(STEPS)):
        K[0] += 1; fresh(word(3, 1) if roll else 0); p = press(); out = [p]
        def dial(): s.slot = 3; return go(lambda: s.pump(0x200C0, 3))
        if at == -1: out.append('DIAL %s' % dial())
        for i, (n, f) in enumerate(STEPS):
            r = go(f) + go(lambda: s.tick(100, 2))
            if [x for x in r if x.startswith(('DRAW', 'JOB', '<'))]: out.append('%s: %s' % (n, r))
            if i == at: out.append('DIAL %s' % dial())
        s.tick(100, 20); a = st()
        if roll: s.pump(0x200C1, 1); s.tick(100, 2)
        e.w32(0xC09B7EE4, 1); e.w8(0xC09B7EE8, 1); e.w32(0xC15147C8, 0); q = press()
        ck(q == 'photo', 'roll' if roll else 'no roll', 'dial after', 'the press' if at < 0 else STEPS[at][0], '|', a, '| next press:', q)
        if q != 'photo' or at in (-1, 1): print('        ', out)
print('RESULT dial3', 'FAIL %d' % bad if bad else 'all ok')
