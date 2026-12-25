"""self-timer (3 s, 10 s) during a film roll: the seconds are counted and shown, the picture afterwards is the old one, the page goes on as without a roll.  python tests/countdown.py CHS|ENG"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
exec(open('tests/gbase.py', encoding='utf-8').read())
s = Q(sys.argv[1]); e = s.e; T = []; im = []
e.hooks[0x14DEFC] = lambda m: (T.append((s.now + m.r[1], m.r[0], m.read_bytes(m.r[2], 8) if m.r[2] else b'')), s.log.append(('POST', '%x' % m.r[0], '%d' % m.r[1])), m.r.__setitem__(0, 0), True)[-1]
left = lambda: e.r32(0xC1514838)
def passes(ms, each=None):
    end = s.now + ms
    while s.now < end:
        s.now += 100; s.tick(0)
        for t in [t for t in T if t[0] <= s.now]: T.remove(t); s.pump(t[1], t[2]); each and t[1] == 0x62 and each()
def press(): s.pump(0x10030); s.pump(3, 1); s.pump(0x10032); s.pump(0x10033); s.pump(0x10031)
SC = scene()
CASES = (('roll, 10 s', word(5, 1), 2), ('roll, 3 s', word(20, 1), 1), ('roll without the finder, 3 s', word(5, 1) & ~8, 1), ('roll, upright, 3 s', word(5, 1) | 0x10, 1))
name, w, k = CASES[int(sys.argv[2])]
def run(w):
    """a press with the timer on -> seconds left after the press and after every alarm, pictures"""
    T.clear(); s.fresh(w); T.clear(); s.props = {0x27: k}; s.tick(100, 3); a = fast(s, SC).tobytes(); L = []; P = []
    press(); s.tick(100, 1); L.append(left()); P.append(fast(s, SC))
    passes((5 if k == 1 else 12) * 1000, lambda: (s.tick(100, 1), L.append(left()), P.append(fast(s, SC)))); s.tick(100, 3); return a, L, P, fast(s, SC).tobytes()
_, want, Q0, _ = run(0); a, L, P, b = run(w)
ck(L == want and L[-1] == 0, name, 'seconds as without a roll', want, L)
ck(len({p.tobytes() for p in P}) == len(set(L)), name, 'one picture for every second', len({p.tobytes() for p in P}))
ck(a == b, name, 'afterwards the picture from before')
s.expose(); s.closed(36); s.tick(100, 3); s.pump(0x200C1, 1); s.tick(100, 2); ck(s.rw()['state'] == 'READY' and s.rw()['taken'] == (w >> 8 & 255) + 1, name, 'photo counted, wound on', s.rw()['state'], s.rw()['taken'])
im = [Q0[0], P[0], P[-2], P[-1]]
o = Image.new('RGB', (2 * 543, len(im) // 2 * 363), (120, 60, 60)); [o.paste(i.resize((540, 360), Image.LANCZOS), (1 + 543 * (k % 2), 1 + 363 * (k // 2))) for k, i in enumerate(im)]; o.save(OUT + 'countdown_%s_%s.png' % tuple(sys.argv[1:3]))
print('RESULT countdown', *sys.argv[1:3], 'FAIL %d' % bad if bad else 'all ok')
