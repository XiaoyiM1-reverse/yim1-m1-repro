"""a finger lies on one of our pages, a key (half press) leads to the photo page, the finger is lifted there: nothing may be switched.  And: LIVE / DATE still react to a real tap, also right after that.
python tests/finger.py CHS|ENG"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
exec(open('tests/base2.py', encoding='utf-8').read())
D0, D1 = 0x400D0, 0x400D1; s = Q(sys.argv[1]); e = s.e; bad = 0
def say(ok, *t):
    global bad; bad += not ok; print('  ok  ' if ok else '  FAIL', *t, flush=True)
W = lambda: (e.r32(0xC1411084), e.r32(0xC141108C), e.r32(0xC141107C), e.r32(0xC1411090))
for x, y, what in ((270, 20, 'DATE'), (370, 20, 'LIVE'), (300, 400, 'the middle')):
    for hold in (0, 60, 300, 1500):
        s.fresh(); s.down(); s.tick(100, 7); p = s.page(); a = W(); s.t(D0, x, y); s.now += hold; s.pump(0x10030); s.tick(20, 1); q = s.page(); s.t(D1, x, y); s.pump(0x10031); s.tick(100, 2)
        say(p == 0x4000 and q == 0 and W() == a, 'finger over %s, held %d ms: page %x -> %x, words' % (what, hold, p, q), [hex(v) for v in a], [hex(v) for v in W()], 'left over', s.var('finger') if 'finger' in str(getattr(s, 'sym', '')) else '')
        if what != 'the middle':
            s.tick(100, 7); a = W(); s.ptap(x, y); s.jobs.clear() if hasattr(s, 'jobs') else 0; say(W() != a, 'a real tap on', what, 'afterwards switches it')
print('RESULT finger', sys.argv[1], 'FAIL %d' % bad if bad else 'all ok')
