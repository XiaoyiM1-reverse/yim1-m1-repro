"""official set-up 3D7FA0 with the module's changes in memory: our numbers = tables computed here from the list, every other number = exactly
the writes of the flashed program without the module.   python tests/t_regs.py KIND[:0 official numbers|:1 ours] ..."""
import json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from common import *
import films
from gui import E3
GEN = 0x3D7FA0; F, O = built(); LOOKS = looks()
NO_LOOK = (0x15, 0x16, 0x17)
def fresh(mod=True):
    e = E3(); e.io_read = lambda a, s: 0; e.max_insn = 3_000_000; e.hooks[0x240C00] = lambda m: True
    if mod:
        e.write_bytes(0x415DA000, F); e.write_bytes(0x415FE000, bytes(0x1000)); e.alias()
        e.hooks[0x2D40] = lambda m: (m.dcache.clear(), True)[1]; e.hooks[0x2CE8] = e.hooks[0x5118] = e.hooks[0x515C] = lambda m: True
        e.w32(0xC09C55E8 + 16, 0)                                # page not constructed here
        e.call(O.sym['look_install'])
        assert e.r32(0x3E6668) != 0xEB000029
    return e
def run(e, kind, mode, st):
    """on a copy of the memory"""
    c = e.copy(); c.code_hooks = {}
    x = c.alloc(0x200); c.w32(x + 0x70, 200)
    for k, v in st.items(): c.w32(x + k, v)
    c.w32(x + 0x44, mode)
    keep = [0x40000000 + i for i in range(4, 12)]; c.r[4:12] = keep
    io, mem = [], []
    c.log_w = lambda a, s, v, pc: (io if 0x20000000 <= a < 0x40000000 else mem).append((a, s, v)) if not 0xF0000000 <= a < 0xF0080000 else None
    ptr = []; c.code_hooks[0x3E6DA0] = lambda m: ptr.append(m.r[0])
    behind = []; c.code_hooks[0x3E6DA0] = lambda m: (ptr.append(m.r[0]), behind.append(m.r[1]))
    try: r = c.call(GEN, kind, x)
    except Exception as ex: return 'stops: %s' % ex, None, None, None, None
    assert c.r[4:12] == keep
    return io, mem, r, ptr, behind
def expected(d):
    w, b = {}, 0x3011D5C0
    y = [d['black']]
    for i in range(16): y.append(y[-1] + d['slope'][i] + d['slope'][i + 1])
    s = d['slope']; w[b] = 1 | y[0] << 16
    for i in range(1, 16, 2): w[b + 0x44 + 2 * (i - 1)] = y[i] | (y[i + 1] << 16 if i < 15 else 0)
    for i in range(0, 17, 2): w[b + 0x64 + 2 * i] = s[i] | (s[i + 1] << 16 if i < 16 else 0)
    for i, (l, c, h) in enumerate(d['node']):
        a, n = (0x3011D0E0 + 4 * i, 0x40) if i < 16 else (0x3011D560 + 4 * (i - 16), 0x20)
        w[a], w[a + n], w[a + 2 * n] = 4 * l, 32 * c, int(films.NODES[i]) + 32 * h & 0xFFFFFFFF      # below 0 and above 65535 as in official records (vivid: -1680, chrome: 66891)
    if d['chroma']:
        rr, rg, rb, gg, gr, gb, bb, br, bg = [x & 0x7FF for x in d['chroma']]
        w.update({0x30115118: rr, 0x3011511C: rg | rb << 16, 0x30115120: gg, 0x30115124: gr | gb << 16, 0x30115128: bb, 0x3011512C: br | bg << 16,
                  0x30116010: rg})                                 # the official program lets this one follow the matrix (isp_bottomup.md, YUVHMF)
    return w
mp = {int(k, 16): int(v, 16) for k, v in json.load(open('data/shadowmap.json'))['registers'].items()}
inv = {}
for reg, sh in mp.items(): inv.setdefault(sh, reg)
def name(a):
    a = a - 0x30000 if 0x30240000 <= a < 0x30248000 else a
    return inv.get(a, a)
def job(kind, part):
    old, new = fresh(False), fresh(True); bad, n, txt = 0, 0, []
    states = [{}, {0x70: 6400}, {0x13C: 1}, {0x13C: 2}, {0x50: 0x31}, {0x178: 10}, {0x10: 5, 0x14: 5}, {0x10: 5, 0x14: 13}] if kind in (0, 1, 3) else [{}]
    free = [m for m in range(0x24, 0x40) if m not in (0x26, 0x27) and m not in [l['number'] for l in LOOKS]]
    for st in states:
        std = run(old, kind, 0, st)
        for m in () if part == 1 else (0, 0x18, 0x27, 0x01, 0x26) + ((2, 0xFFFFFFFF) + tuple(free) if not st and kind in (0, 1, 3) else (0x2C, 0x2F) if not st else ()):
            a, b = run(old, kind, m, st), run(new, kind, m, st); n += 1
            if a != b: bad += 1; txt.append('kind %#x number %#x state %s: NOT the same as without the module' % (kind, m, st))
        for i, d in () if part == 0 else enumerate(LOOKS):
            a, b = run(old, kind, d['number'], st), run(new, kind, d['number'], st); n += 1
            if a[:2] != std[:2] or a[3:] != std[3:]: bad += 1; txt.append('kind %#x number %#x state %s: without the module NOT the same as Standard' % (kind, d['number'], st))
            if kind in NO_LOOK or isinstance(a[0], str):
                if a != b: bad += 1; txt.append('kind %#x number %#x: differs, should not' % (kind, d['number']))
                continue
            io, mem, r, ptr, behind = b
            got = {}
            for x, s, v in io: got[name(x)] = v              # the last value counts, defaults are written first
            want = {name(mp.get(k, k)): v for k, v in expected(d).items()}
            if st.get(0x10) == 5 and st[0x14] in (5, 8, 10): want = {k: v for k, v in want.items() if not 0x3011D5C0 <= k < 0x3011D64C}
            miss = [hex(k) for k, v in want.items() if got.get(k) != v]
            ref = {}
            for x, s, v in a[0]: ref[name(x)] = v
            extra = [hex(k) for k in got if got[k] != ref.get(k) and k not in want]
            seq = [x[:2] for x in io] == [x[:2] for x in a[0]]
            gam = (O.sym['look_gamma%d' % i] | 0xC0000000) + (4096 if a[3] == [0xC09F075C] else 0) if d['gamma'] else a[3][0]
            ok = not miss and not extra and seq and r == a[2] and ptr == [gam] and len(ptr) == 1 and behind == a[4]
            bad += not ok
            if not ok or (kind in (0, 1, 3) and not st): txt.append('kind %#x state %s number %x %s: %d registers as computed, wrong %s, others changed %s, same order %s, gamma table %s (official %s)' % (kind, st, d['number'], d['en'], len(want) - len(miss), miss[:4], extra[:4], seq, [hex(x) for x in ptr], [hex(x) for x in a[3]]))
    return kind, n, bad, txt
if __name__ == '__main__':
    t = time.time(); N = B = 0
    for k in sys.argv[1:]:
        k, p = (k.split(':') + ['2'])[:2]; k, n, b, txt = job(int(k, 0), int(p)); N += n; B += b
        for l in txt: print(l, flush=True)
    print('kinds %s: %d runs, %d wrong, %.0f s' % (' '.join(sys.argv[1:]), N, B, time.time() - t))
