"""film roll of the merged module in the whole simulated camera (official kernel, program, card image, picture hardware that really works on the memory):
python tests/cam_roll.py SCENE [film=1] [size=36] [taken=0] [up=0] [stamp=0] [finder=1] [review=0] [raw=0] [asp=0] [live=0] [turn=1] [name=..]
scenes: single three end pulled quick off none (= no roll)"""
import os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
t0 = time.time(); SCENE = sys.argv[1]; NM = next((a[5:] for a in sys.argv if a.startswith('name=')), SCENE)
os.environ['CAMOUT'] = 'tests/out'; sys.argv[1] = 'roll_' + NM; sys.argv += ['mod=1']
g = open('sim/geo.py', encoding='utf-8').read()
exec(compile(g, os.path.abspath('sim/geo.py'), 'exec'), globals())                     # camera, stand-ins, files(), parts(), G()
import build_module
ROLL, FIRST, LAST = 0xC1411090, 0xC1411098, 0xC14110A0; bad = 0
def ck(ok, *w):
    global bad
    print('  ok  ' if ok else '  FAIL', *w, flush=True); bad += not ok
def st(): r = c.r32(ROLL); return dict(magic=chr(r >> 24) if r >> 24 else '', size=r >> 16 & 255, taken=r >> 8 & 255, film=r >> 6 & 3, up=r >> 4 & 1, date=r >> 2 & 1, state=['OFF', 'READY', 'EXPOSED', 'FULL'][r & 3], last='%d/%d' % (c.r32(LAST) >> 16, c.r32(LAST) & 0xFFFF))
S.MOD = build_module.cached(); c, old = S.begin(mod=True); live = G('live')
if not live: c.w32(0xC1411084, 0x46464F4C)
c.w8(UI + 0xC9, G('code', 0xE)); c.w8(0xC14011CC, G('asp')); c.w8(0xC14C7D62, G('asp')); c.w8(CAM + 0x24, G('raw')); c.w8(UI + 0xBF, 0); c.w8(0xC140118E, 1)
def clock(m): m.r[0] = calendar.timegm(NOW); return True
c.hooks[0x109EE8] = clock
def pos(m): m.r[0] = G('turn', 1); return True
c.hooks[0x125EBC] = pos
hardware(c)
def fill(m): a, n, v = m.r[:3]; m.write_bytes(0x40000000 | (a << 2) & 0x1FFFFFFF, struct.pack('<I', v) * n)
c.code_hooks[0x218734] = fill; c.code_hooks[0x218844] = fill
FL = []                                                                                                 # a flash chip that takes every block; the words of the roll in the block
c.hooks[0xF479C] = lambda m: (FL.append((round(m.ms()),) + tuple(hex(m.r32(m.r[1] + o)) for o in (0x240, 0x24C, 0x254, 0x22C))), m.r.__setitem__(0, 1), True)[2]
c.hooks[0x311060] = lambda m: (m.w32(m.r[1], 1), m.r.__setitem__(0, 0), True)[2]                        # the clock chip: it runs and says this time
c.hooks[0x311034] = lambda m: (m.write_bytes(m.r[1], struct.pack('<6h', *NOW)), m.r.__setitem__(0, 0), True)[2]
def applied(m):                                                                                         # the image processor has taken the new colours (440B8 waits for it)
    if m.r[14] != 0x440BC: return
    m.r[0] = 0; return True
c.hooks[0x2866C] = applied
def job(m):
    q = m.r[0]
    if m.r32(q) == 1: m.cblk = words(m, m.r32(q + 0xC), 13)
    return start(m)
start = c.hooks[0x2C4448]; c.hooks[0x2C4448] = job
word = 0x52 << 24 | G('size_', 36) << 16 | G('taken') << 8 | G('film', 1) << 6 | G('up') << 4 | 8 | G('stamp') << 2 | 1
def begin():
    if G('fx'): import fxcam; fxcam.attach(c, G('slow', 1200), G('real'))
    if SCENE == 'none': c.w32(0xC141107C, 0x58 << 24 | 0x21 | G('fx') << 12); return
    if SCENE == 'quick': c.w32(FIRST, 0x1234567); c.w32(LAST, 0); c.w32(ROLL, word); return                 # words as they come from the flash
    c.w32(0xC141107C, 0x58 << 24 | G('film', 1) | {36: 0, 54: 1, 72: 2}[G('size_', 36)] << 2 | G('stamp') << 4 | 0x20 | G('up') << 6 | G('fx') << 12)
    c.w32(0xC1424AFC, 500)                                                                               # pictures left, normally written by the display part
    print('roll_begin ->', c.call_gui(c.o.sym['roll_begin'])); c.run(300)
    if G('taken'): c.w32(ROLL, c.r32(ROLL) | G('taken') << 8)
    c.w8(UI + 0xC9, G('code', 0xE))                                                                     # taking over the colours has read the stored picture size again
looks = []
if SCENE == 'quick': begin(); half(c); c.run(30)                                                        # battery change in a roll: words from the flash, no module yet, pressed straight through
else:
    half(c); c.run(2200 if live else 500); c.gui(0x7D0FC, c.block(0, 0, 0)); c.run(200); begin(); half(c); c.run(400)
print('roll', st(), 'module', hex(c.r32(0x132D9C)))
c.code_hooks[0x3E6668] = lambda m: looks.append(m.r[0])                                                # number of the look that the photo is made with
watch(c)
if c.stamps is not None and 'half_enc' in c.o.sym: c.code_hooks[c.o.sym['half_enc']] = c.code_hooks.pop(0x121388)                         # the crop comes after the date: compare before it
if 'review' in ARG: c.w8(0xC1401134, G('review'))
nf = 2 if G('raw') == 2 else 1; closed = lambda m: sum(s.startswith('photo file is closed') for _, s in m.marks)
def shot(n=1):
    k, e = closed(c), len(c.exps); press(c)
    try: c.run_until(lambda m: len(m.exps) > e, 9000)
    except Exception as x: print('no exposure:', repr(x)[:120])
    print('   at the exposure:', st()); c.run(100); release(c)
    try: c.run_until(lambda m: closed(m) >= k + n * nf, 20000)
    except Exception as x: print('no file:', repr(x)[:120])
    c.run(300); print('   file closed:    ', st(), '| live view', [(round(t - c.exps[-1]), x) for t, x in c.lvlog[-3:]] if c.exps else '')
wind = lambda: c.w32(ROLL, c.r32(ROLL) & ~3 | 1) if c.r32(ROLL) & 3 == 2 else None
T = G('taken')
if SCENE in ('single', 'none', 'quick'): shot(); ck(st()['taken'] == (T + 1 if SCENE != 'none' else 0) and st()['state'] == ('EXPOSED' if SCENE != 'none' else 'OFF'), 'count', st())
if SCENE == 'three':
    for k in range(3):
        if k: wind(); half(c); c.run(200)
        ARG['pic'] = str((4, 2, 6)[k]); shot()
    ck(st()['taken'] == T + 3, 'three photos counted', st())
if SCENE == 'end': shot(); ck(st()['state'] in ('FULL', 'OFF') and st()['taken'] == T + 1, 'last photo: the roll is full', st())
if SCENE == 'pulled':
    c.w32(0xC14010D0, 0); press(c); c.run(4000); release(c); c.run(500); print('  marks', [s for _, s in c.marks][-6:]); ck(st()['taken'] == T and st()['state'] == 'READY', 'card not usable: not counted, the film is still there', st())
if SCENE == 'off':
    shot(); FL.clear()
    q = c.block(0, 0, 0); c.w8(q + 2, 1); c.w8(q + 3, 6); c.hooks[0x202EC] = lambda m: (m.r.__setitem__(0, 0), True)[1]
    try: c.call_gui(0x20AE0, q, limit=4000)
    except Exception as x: print('stopped', repr(x)[:100])
    print('   flash writes on the way to switching off:', FL); ck(any(int(x[1], 16) == c.r32(ROLL) for x in FL), 'the state of the roll goes to the flash when the camera is switched off')
if SCENE not in ('none', 'quick', 'off'): print('flash writes', FL); ck(len(FL) == (4 if SCENE == 'end' else 2), 'one flash write (two copies) for the start, none for a photo, one for the end', len(FL))
r, t = files(c); lists = {p: r.read(t[p]).decode('latin1') for p in t if 'ROLLS' in p.upper()}; print('card problems', r.problems[:3], 'errors', c.errors[:3], 'lists', lists)
ck(not r.problems and not c.errors, 'card and program without faults')
new = sorted(p for p in t if p not in old and 'ROLLS' not in p.upper()); jp = [p for p in new if p.endswith('JPG')]
for p in new:
    d = r.read(t[p]); fn = 'work/test/%s_%s' % (NM, p.split('/')[-1]); open(fn, 'wb').write(d); print('file', p, len(d), hashlib.sha256(d).hexdigest()[:16], '->', fn, '| clip' if d[-1020:-1016] == b'\x02\0\0\0' or b'M1LV' in d[-16:] else '')
    if p.endswith('JPG'):
        e, th, pv = parts(d); I = lambda b: PIm.open(_io.BytesIO(b)).size; print('   main', I(d), 'EXIF', e, 'preview', I(pv), len(pv), 'thumbnail', I(th), len(th)); im = PIm.open(_io.BytesIO(d)).convert('RGB'); im.resize([v // 6 for v in I(d)]).save(fn[:-4] + '.png'); PIm.open(_io.BytesIO(th)).save(fn[:-4] + '_th.png'); PIm.open(_io.BytesIO(pv)).save(fn[:-4] + '_pv.png')
        want = (2912, 3888) if G('up') and not G('asp') and SCENE != 'none' else {0: (5184, 3888), 1: (5184, 3456), 2: (5184, 2920), 3: (3888, 3888)}[G('asp')]
        if G('code', 0xE) == 0x10: want = (4576, 6120) if G('up') else (8160, 6120)
        if G('code', 0xE) == 1: want = (640, 480)
        if want: ck(I(d) == want, 'size', I(d), want)
        if want == (2912, 3888): ck(I(pv) == (816, 1080), 'preview', I(pv))
if SCENE not in ('none', 'pulled'):
    n = c.r32(ROLL) >> 8 & 255; L = ''.join(lists.values()); ck(len(L) == 32 * len(jp) and all(q.split('/')[-1] in L for q in jp), 'list', repr(L)); ck(len(jp) == n - T, 'files on the card = photos counted', len(jp), n - T)
print('looks at the photos', sorted({hex(x) for x in looks}), 'dates printed', len(c.stamps)); ck(SCENE == 'none' or looks and looks[-1] == 0x28 + G('film', 1), 'film', [hex(x) for x in looks[-4:]])
for x in c.stamps: print('   date boxes', x['boxes'], 'of', x['size'])
k = c.stacks(); print('stacks', {hex(e): v for e, v in k.items() if e in (0x26A64, 0x121D34, 0x121930, 0x120D0C, 0x7E294)})
for t_, s_ in c.marks:
    if c.exps and t_ >= c.exps[0] - 1 and len(c.marks) < 60: print('  %8.0f %s' % (t_ - c.exps[0], s_))
if G('fx'):
    print('effects', [{k: v for k, v in x.items() if v} for x in c.fxs]); V = lambda n: c.r32(c.o.sym[n] & 0x0FFFFFFF | 0x40000000); print('   counted', V('fx_count'), 'last ms', V('fx_last'), 'longest', V('fx_longest'), 'foreign', V('fx_foreign'))
    some = G('fx') == 4; ck(1 <= len(c.fxs) <= len(jp) and c.fxs[0]['t'] < c.exps[0] + 2500 if some else len(c.fxs) == G('nfx', len(jp)), 'photos with effects' + (': the first one, others by chance' if some else ''), len(c.fxs), G('nfx', len(jp)))
print('RESULT', NM, 'FAIL %d' % bad if bad else 'all ok', '%.0f s' % (time.time() - t0), flush=True)
