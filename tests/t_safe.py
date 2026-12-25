"""1. registers behind every changed place: with the module the same as without it, for the official modes
2. nothing changes when one old word is different; a second look_install changes nothing
3. all text numbers, the scene page's pictures"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from tap import *
f, o = built(); P = look_patches(o)
part = int(sys.argv[1])
def mem(e): return {k: bytes(v) for k, v in e.phys.items()}
def diff(a, b): return [(k << 12) + i for k in b for i in range(0, 4096, 4) if a.get(k, bytes(4096))[i:i + 4] != b[k][i:i + 4]] if True else 0
def changed(a, b): return [x for k in b if a.get(k, bytes(4096)) != b[k] for x in ((k << 12) + i for i in range(0, 4096, 4)) if a.get(k, bytes(4096))[x & 0xFFF:(x & 0xFFF) + 4] != b[k][x & 0xFFF:(x & 0xFFF) + 4]]
base = new('CHS'); ready(base); start(base); slot(base, 1); base.w32(GUISLOT, 1); base.max_insn = 60_000_000
def clone(e): c = e.copy(); c.log = []; c.reqs = []; c.jobs = []; return c
if part == 0:
    a = clone(base); put(a)
    m0 = mem(a); ok = 0
    for p in P:
        c = clone(a); c.w32(0x40000000 + p[0], p[1] ^ 0x100); m1 = mem(c); c.dropped = []; install(c); ok += mem(c) == m1 and not c.dropped
    print('one old word different: nothing changed in %d of %d cases' % (ok, len(P)))
    c = clone(a); c.dropped = []; install(c); m2 = mem(c); w = changed(m0, m2)
    print('install changes', [hex(x) for x in w if not 0x15FE000 <= x < 0x15FF000 and not 0xF0000000 <= x], '+ button of %d words' % sum(0x15FE000 <= x < 0x15FF000 for x in w))
    print('cache lines dropped: each changed word', sorted(c.dropped) == sorted((p[0], p[0] + 3) for p in P)); c.dropped = []; n = c.icount
    install(c); print('second call changes', [hex(x) for x in changed(m2, mem(c)) if x < 0xF0000000], 'dropped', c.dropped, 'instructions', c.icount - n)
    for q in P: assert c.r32(q[0]) == word(q)
elif part == 1:                                                          # registers at the word behind each changed place
    mod = clone(base); put(mod); install(mod); JUMPS = {p[0]: p[2] == 0xEA000000 for p in P if p[2]}
    snap = {0: [], 1: []}
    for k, e in enumerate((base, mod)):
        for at in JUMPS:
            def g(m, at=at, k=k): snap[k].append((at, tuple(m.r[:13]) + ((m.r[14],) if JUMPS[at] else ()), m.r[13], m.n, m.z, m.c, m.v))
            e.code_hooks[at + 4 if at != 0x487AC else 0x487B4] = g
    def both(fn):
        for e in (base, mod): fn(e)
    for v in (0, 2, 1, 3, 4):
        both(lambda e: (page(e), ev(e, 0x400D0, *CELL[v]), ev(e, 0x400D1, *CELL[v]), work(e)))
    for v in (1, 4):                                                     # flick: down, gesture message, up -> the page closes without a change
        both(lambda e: (e.log.clear(), ev(e, 0x400D0, *CELL[v]), ev(e, 0x400D9, 300, 238), ev(e, 0x400D1, 300, 238), e.jobs.clear()))
        print('flick over button', v, 'steps', base.log, 'same with the module:', base.log == mod.log, 'chosen flags', state(base, 1)['chosen'], state(mod, 1)['chosen'])
    both(lambda e: (setval(e, 0x69, 3), e.call(0x1693FC)))
    both(lambda e: (e.call(0x169358, PAGE, 0), e.call(0x43710, 0), e.call(0x41960, 0, 3)))
    seen = {}; bad = {}
    a, b = snap[0], snap[1]
    for at in JUMPS:                                                     # compare per place: the sixth button adds calls elsewhere
        x, y = [q[1:] for q in a if q[0] == at], [q[1:] for q in b if q[0] == at]; seen[at] = (len(x), len(y)); d = []
        for p, q in zip(x, y):
            rs = [i for i in range(len(p[0])) if p[0][i] != q[0][i]]; fl = p[2:] != q[2:]; sp = p[1] != q[1]
            if rs or fl or sp: d.append((rs, 'flags' if fl else '', 'sp' if sp else '', [(hex(p[0][i]), hex(q[0][i])) for i in rs][:2]))
        if d or len(x) != len(y): bad[at] = d
    for at in JUMPS: print('%06X passed %s, %s' % (at, seen[at], 'all registers and flags as without the module' if at not in bad else 'differs: %s' % bad[at][:3]))
elif part == 2:
    mod = clone(base); put(mod); install(mod); bad = 0
    for i in list(range(0, 0x1F0)) + [0x1F0 + NL, 0x1FF, 0x200, 0x7FFFFFFF, 0xFFFFFFFF]:
        r = []
        for e in (base, mod):
            for k in range(13): e.r[k] = 0x1000 + k
            e.call(0x2EB70, i); r.append((e.r[:13], e.n, e.z, e.c, e.v))
        bad += r[0] != r[1]
    print('text numbers: %d asked, %d answered differently' % (0x1F0 + 5, bad))
    for k in range(NL):
        for i in range(13): mod.r[i] = 0x1000 + i
        a = mod.call(0x2EB70, 0x1F0 + k); keep = mod.r[3:12] == [0] + [0x1000 + i for i in range(4, 12)]; s = b''
        while mod.read_bytes(a, 2) != b'\0\0': s += mod.read_bytes(a, 2); a += 2
        print('text %X =' % (0x1F0 + k), s.decode('utf-16-be'), '| r3-r11 untouched', keep)
    SC = 0xC09C5A34; pg = [IM.u32(0x61BB10 + 4 * i) for i in range(54)]; sc = [p for p in pg if base.r32(p) == 0x1E00]
    out = []
    for e in (base, mod):
        clear(e); e.jobs = []; got = []; e.code_hooks[0x15FDC4] = lambda m: got.append([m.r32(m.r32(m.r[0]) + 4 * i) for i in range(m.r32(m.r[0] + 4))])
        e.call(e.r32(sc[0] + 0x41C), sc[0], 0); out.append((got, e.jobs, {p: e.read_bytes(a, 720 * 480) for p, a in planes(e).items()}))
    print('scene page: pictures', out[0][0], 'same with the module:', out[0] == out[1])
