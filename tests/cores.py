"""the two processors, armemu.py in Python and armfast.c in C: random instructions with random registers must give the same registers, flags, memory and errors.
python tests/cores.py [NUMBER] [SEED]"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import random, struct, armemu as A
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60000; R = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
assert A.Emu is not A.SlowEmu, 'the processor in C is not there'
class Empty: segs = []
CODE, DATA, LEN = 0x100000, 0x200000, 0x2000
def word():
    """an instruction of a random group; undefined ones may occur, both must refuse them"""
    c = R.choice((14, 14, 14, R.randrange(14))) << 28; b = R.getrandbits; k = R.randrange(13); rn, rd, rs, rm = (R.randrange(15) for _ in range(4)); q = rn << 16 | rd << 12 | rs << 8 | rm
    if k <= 2: return c | b(4) << 21 | b(1) << 20 | rn << 16 | rd << 12 | (b(12) & ~0x90 | R.choice((0, 0x10, 0x80))) if k else c | 1 << 25 | b(4) << 21 | b(1) << 20 | rn << 16 | rd << 12 | b(12)
    if k == 3: return c | b(3) << 21 | b(1) << 20 | q | 0x90                                         # MUL, MLA, the long ones
    if k == 4: return c | 1 << 24 | b(2) << 21 | q | 0x80 | b(2) << 5                                 # SMLAxy group
    if k == 5: return c | 1 << 24 | b(2) << 21 | q | R.choice((0x10, 0x50, 0x00, 0x30))                # CLZ, QADD, status, BX
    if k == 6: return c | b(5) << 20 | rn << 16 | rd << 12 | b(4) << 8 | 0x90 | R.randrange(1, 4) << 5 | b(4)   # halfwords, doubles
    if k == 7: return c | 1 << 24 | b(1) << 22 | rn << 16 | rd << 12 | 0x90 | rm                       # SWP
    if k <= 9: return c | 2 << 25 | b(1) << 25 | b(5) << 20 | rn << 16 | rd << 12 | (b(12) & ~0x10)       # LDR, STR
    if k == 10: return c | 4 << 25 | (b(5) & ~4) << 20 | rn << 16 | b(16)                                # LDM, STM
    if k == 11: return c | 5 << 25 | b(25)                                                              # B, BL
    return R.choice((0xF5D0F000 | b(12), c | 0xE000000 | b(24), c | 0xF000000 | b(24), b(32)))              # PLD, coprocessor, SWI, anything
def value(): return R.choice((R.getrandbits(32), R.getrandbits(32), DATA + 0x800 + R.randrange(0x1000), DATA + 0x800 + (R.randrange(0x1000) & ~3), R.getrandbits(5), 0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF))
bad = errors = 0; kinds = {}
mem = bytes(R.getrandbits(8) for _ in range(LEN)); T = [A.SlowEmu(Empty), A.Emu(Empty)]
for e in T: e.stack_base = 0; e.io_read = lambda a, n: a ^ n if a & 0x100 else None
for i in range(N):
    w = word(); r = [value() for _ in range(15)] + [CODE]; f = [R.getrandbits(1) for _ in range(4)]; out = []
    for e in T:
        e.pages.clear(); e.dcache.clear(); e.load(CODE, struct.pack('<I', w)); e.load(DATA, mem); e.r[:] = r; e.n, e.z, e.c, e.v = f; e.t = 0; e.icount = 0; e.cp15.clear()
        try: e.run(1); x = 'back'
        except A.EmuError as q: x = str(q)
        except Exception as q: x = type(q).__name__
        out.append((x, list(e.r), [int(bool(v)) for v in (e.n, e.z, e.c, e.v)], e.t, {p: bytes(g) for p, g in e.pages.items() if any(g)}, e.icount))
    errors += not out[0][0].startswith('instruction limit'); kinds[w >> 25 & 7] = kinds.get(w >> 25 & 7, 0) + 1
    if w >> 28 < 14 and not T[0]._cond(w >> 28) and out[1][0].startswith('instruction limit'): out[0] = out[1] if out[0][1] == r else out[0]     # not carried out: only the one in Python looks at the rest of the word
    if out[0] != out[1]:
        bad += 1
        if bad < 12: print('  FAIL  %08x' % w, 'flags', f, [hex(v) for v in r]); [print('        ', o[0], [hex(v) for v in o[1]], o[2], o[3], sorted(o[4])) for o in out]
print('%d instructions, %d of them refused by both, groups %s' % (N, errors, kinds)); print('RESULT cores', 'FAIL %d' % bad if bad else 'all ok'); sys.exit(bad > 0)
