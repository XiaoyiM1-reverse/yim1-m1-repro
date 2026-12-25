"""a self-timer that was broken off (Q) just before our page is opened leaves its number in C1514838: it must not stand in the roll that is begun then.  A real countdown in
the same roll is still shown, and vanishes when it is over.   python tests/countleft.py CHS"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
exec(open('tests/gbase.py', encoding='utf-8').read())
s = Q(sys.argv[1]); e = s.e; T = []
e.hooks[0x14DEFC] = lambda m: (T.append((s.now + m.r[1], m.r[0], m.read_bytes(m.r[2], 8) if m.r[2] else b'')), s.log.append(('POST', '%x' % m.r[0], '%d' % m.r[1])), m.r.__setitem__(0, 0), True)[-1]
left = lambda: e.r32(0xC1514838); shown = lambda: s.var('drawn_more') >> 16 & 31
def passes(ms):
    end = s.now + ms; seen = []
    while s.now < end:
        s.now += 100; s.tick(0)
        for t in [t for t in T if t[0] <= s.now]: T.remove(t); s.pump(t[1], t[2])
        seen.append(shown())
    return seen
def press(): s.pump(0x10030); s.pump(3, 1); s.pump(0x10032); s.pump(0x10033); s.pump(0x10031)
SC = scene()
# a roll without any self-timer before it: the picture to compare with
s.fresh(word(0, 1)); s.tick(100, 7); good = fast(s, SC).tobytes()
# 10 s timer without a roll, broken off after 3 s, our page opened 0.2 s later, roll begun
e.w8(0xC151477C, 0); s.fresh(0); e.w32(0xC151478C, 0); e.w32(0xC09B7EE4, 1); s.props = {0x27: 2}; s.tick(100, 7); T.clear(); press(); s.tick(100, 1); passes(3300)
ck(1 <= left() <= 9, 'counting', left()); s.pump(0x10054); s.pump(0x10055); e.w32(0xC1556D58, 0); s.pump(4, 0); print('  after Q: left', left(), 'ready', e.r32(0xC09B7EE4))
s.now += 200; s.tick(0); s.swipedown(); s.tick(0); ck(s.page() == 0x4000, 'our page'); passes(1500); ck(left() > 0, 'the old number is still in its word', left())
s.props = {0x27: 0}; s.ptap(360, 400); s.tick(100, 7); ck(s.rw()['state'] == 'READY', 'roll begun', s.rw()['state']); n = passes(1500); ck(not any(n), 'no number in the roll', sorted(set(n))); ck(fast(s, SC).tobytes() == good, 'picture of a new roll')
# now a real countdown in this roll
s.props = {0x27: 1}; T.clear(); press(); s.tick(100, 1); a = shown(); n = [a] + passes(5000); ck(a == 2, 'first number of the 2 s timer', a); ck(list(dict.fromkeys(n)) == [2, 1, 0], 'numbers', list(dict.fromkeys(n)))
print('RESULT countleft FAIL %d' % bad if bad else 'RESULT countleft all ok')
