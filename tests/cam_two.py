"""2 in 1 and contact sheet of the merged module in the whole simulated camera (official kernel, program, card image, picture hardware that really works on the memory):
python tests/cam_two.py SCENE [asp=0] [raw=0] [live=0] [stamp=0] [line=1] [right=0] [turn=1] [code=0xE] [shots=2] [quick=0] [q=0] [name=..]
scenes: pair, lost (playback between two photos of a pair), large (50 megapixels between), sheet [n=3] [up=1] [after=1] [flush=1] [stop=1]"""
import os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
t0 = time.time(); SCENE = sys.argv[1]; NM = next((a[5:] for a in sys.argv if a.startswith('name=')), SCENE)
os.environ['CAMOUT'] = 'tests/out'; sys.argv[1] = 'two_' + NM; sys.argv += ['mod=1']
g = open('sim/geo.py', encoding='utf-8').read()
exec(compile(g, os.path.abspath('sim/geo.py'), 'exec'), globals())
import build_module
SETUP, ROLL, FIRST, LAST = 0xC141107C, 0xC1411090, 0xC1411098, 0xC14110A0; bad = 0; RES, END = 0x18E00000, 0x1BCEB400
def ck(ok, *w):
    global bad
    print('  ok  ' if ok else '  FAIL', *w, flush=True); bad += not ok
S.MOD = build_module.cached(); c, old = S.begin(mod=True); live = G('live')
if not live: c.w32(0xC1411084, 0x46464F4C)
if G('stamp'): c.w32(0xC141108C, 0x45544144)
c.w8(UI + 0xC9, G('code', 0xE)); c.w8(0xC14011CC, G('asp')); c.w8(0xC14C7D62, G('asp')); c.w8(CAM + 0x24, G('raw')); c.w8(UI + 0xBF, 0); c.w8(0xC140118E, 1)
if G('q'): c.w8(UI + 4, G('q'))                                                                        # 2 Fine, 3 Super Fine, others normal
def clock(m): m.r[0] = calendar.timegm(NOW) + int(m.ms() / 1000); return True
c.hooks[0x109EE8] = clock
def pos(m): m.r[0] = G('turn', 1); return True
c.hooks[0x125EBC] = pos
hardware(c)
def fill(m): a, n, v = m.r[:3]; m.write_bytes(0x40000000 | (a << 2) & 0x1FFFFFFF, struct.pack('<I', v) * n)
c.code_hooks[0x218734] = fill; c.code_hooks[0x218844] = fill
c.hooks[0xF479C] = lambda m: (m.r.__setitem__(0, 1), True)[1]                                          # flash chip that takes every block
c.hooks[0x311060] = lambda m: (m.w32(m.r[1], 1), m.r.__setitem__(0, 0), True)[2]
c.hooks[0x311034] = lambda m: (m.write_bytes(m.r[1], struct.pack('<6h', *NOW)), m.r.__setitem__(0, 0), True)[2]
def applied(m):
    if m.r[14] != 0x440BC: return
    m.r[0] = 0; return True
c.hooks[0x2866C] = applied
def job(m):
    q = m.r[0]
    if m.r32(q) == 1: m.cblk = words(m, m.r32(q + 0xC), 13)
    if m.r32(q) != 2 or (m.engines[1] is not None and m.engines[2] is not None): return start(m)        # 2 = decode: done by PIL, only without scaling
    e = 1 if m.engines[1] is None else 2; b = [m.r32(q + 4 + 4 * i) for i in range(4)]; z = [m.r32(b[2] + 4 * i) for i in range(19)]; src, dst = m.r32(b[1]), m.r32(b[1] + 4)
    im = PIm.open(_io.BytesIO(m.read_bytes(0x40000000 | src, 0x80000))); im.load(); decoded.append((round(m.ms()), im.size))
    assert im.size == (z[6], z[7]) and not any(z[:6]), ('this stand-in cannot scale', im.size, z)
    m.write_bytes(0x40000000 | dst, yuv.words(im.convert('RGB')).tobytes()); m.w8(q + 0x19, e)
    j = m.engines[e] = {'what': 'decode', 'done': False, 'who': m.who(), 'data': [m.read_bytes(x, n) for x, n in zip(b[:3], (0x18, 0x14, 0x4C))] + [bytes(8)]}
    m.at(m.now() + 2000 + z[6] * z[7] / 150, lambda mm: j.__setitem__('done', True)); m.r[0] = 0; return True
decoded = []; start = c.hooks[0x2C4448]; c.hooks[0x2C4448] = job
def var(n, i=0): return c.r32((c.o.sym[n] & 0x0FFFFFFF | 0x40000000) + 4 * i)
def call(n, *a): return c.call_gui(c.o.sym[n], *a)
def low(): return [c.r32(0x40000000 | x) for x in (0x8F9BC, 0x908C8, 0x9D55C, 0x9F3AC, 0x911E8)]
LOWW, HIGHW = [RES, RES] + [RES >> 2] * 3, [0x1D203C00] * 2 + [0x1D203C00 >> 2] * 3
STATE = lambda: dict(have=var('have'), under=var('under'), joining=var('joining'), sent=var('sent'), written=var('written'), shown=call('two_shown'))
COUNT = lambda: dict(waiting_photos=c.r32(0xC1513908), waiting_bytes=c.r32(0xC151390C), blocks='%d of %d' % (c.r32(0xC151397C), c.r32(0xC1513978)))
NUMBERS = lambda: {hex(a): c.r32(a) if a not in (0xC14C4BB2,) else c.r16(a) for a in (0xC1409404, 0xC1409410, 0xC14010E4, 0xC1424AFC, 0xC14093AC, 0xC1410954)}
c.w32(0xC1424AFC, 500); c.w32(0xC09BBF58 + 0x184, 0xC09B8088)
half(c); c.run(2200 if live else 500); c.gui(0x7D0FC, c.block(0, 0, 0)); c.run(200)                     # the module comes
print('module', hex(c.r32(0x132D9C)), 'bracketing', c.call_gui(0x15728C, 0x6B), 'drive', c.call_gui(0x15728C, 0x64), 'lapse', c.call_gui(0x15728C, 0x15), 'mode', c.call_gui(0x40A28))
def lay(m): lays.append((round(m.ms()), m.who(), hex(m.r32(0x4008F9BC))))
lays = []; c.code_hooks[0x8FA8C] = lay
if G('fx'): import fxcam; fxcam.attach(c, G('slow', 1200), G('real'))
def rec(m):                                                                                             # 121388: every part of a file of ours has to lie in our memory: address + limit
    r = m.r[3]; o5 = r + 0x220; a = [m.r32(r + 0x113C + 4 * k) & 0x3FFFFFFF for k in range(4)]; lim = 0x7A53, m.r32(o5 + 0x70) + 0x24D, m.r32(o5 + 0xE4) + 0x24D, m.r32(o5 + 0x158)
    main = m.r32(r + 0xBF0) & 0x3FFFFFFF; print('%8.1f 121388: main %x %dx%d EXIF %dx%d parts %s' % (m.ms(), main, m.r32(r + 0xBFC), m.r32(r + 0xC00), m.r32(o5 + 8), m.r32(o5 + 12), ' '.join('%x+%x' % x for x in zip(a, lim))))
    q = sorted(zip(a, lim))
    if main == RES: ck(all(RES <= x < x + n <= END for x, n in q) and all(q[i][0] + q[i][1] <= q[i + 1][0] for i in range(3)), 'our parts lie in our memory, one behind the other')
    elif low() == LOWW: ck(all(x + n <= RES for x, n in q) and main + 2 * m.r32(r + 0xC04) * m.r32(r + 0xC08) <= RES, "the photo's own parts end below our memory")
watch(c)
if c.stamps is not None: c.code_hooks[c.o.sym['half_enc']] = c.code_hooks.pop(0x121388)
c.code_hooks[0x121388] = rec
nf = 2 if G('raw') == 2 else 1; closed = lambda m=None: sum(s.startswith('photo file is closed') for _, s in c.marks)
def settle(): c.run_until(lambda m: not (live and any(q[0] for q in m.clips())), 9000); c.run(400)
def shot(files, wait=True):
    k, e = closed(), len(c.exps); press(c)
    try: c.run_until(lambda m: len(m.exps) > e, 12000)
    except Exception as x: ck(0, 'no exposure:', repr(x)[:120])
    c.run(60); s = STATE(); c.run(40); release(c)
    if wait:
        try: c.run_until(lambda m: closed() >= k + files, 25000)
        except Exception as x: ck(0, 'no file:', repr(x)[:120], c.errors[:2])
        settle()
    print('   exposure', s, '| later', STATE(), COUNT()); return s
def pictures():
    r, t = files(c); out = {}
    for p in sorted(t):
        if p in old or 'ROLLS' in p.upper(): continue
        d = r.read(t[p]); fn = 'work/test/two_%s_%s_%s' % (NM, p.split('/')[-2][:3], p.split('/')[-1]); open(fn, 'wb').write(d); q = S.index(d); w = ''
        if p.endswith('JPG'):
            im = PIm.open(_io.BytesIO(d)); im.load(); e, th, pv = parts(d); x = im.getexif(); y = x.get_ifd(0x8769); pw = pv and PIm.open(_io.BytesIO(pv)).size
            w = '%dx%d EXIF %s orientation %s small %s %d thumbnail %s time %s' % (*im.size, (y.get(0xA002), y.get(0xA003)), x.get(0x112), pw, len(pv or b''), th and PIm.open(_io.BytesIO(th)).size, y.get(0x9003)); out[p] = im.convert('RGB'), q, (y.get(0xA002), y.get(0xA003)), x.get(0x112), pw
            im.convert('RGB').resize([v // 6 for v in im.size]).save(fn[:-4] + '_s.png')
        print('file', p, len(d), w, '| clip of %d pictures' % q['n'] if q else '')
    print('card problems', r.problems[:3], 'errors', c.errors[:3]); ck(not r.problems and not c.errors, 'card and program without faults'); return out
def middle(im, pw, ph): w, h = im.size; cw = h * 3 // 4 & ~15; x = (w - cw) // 2 & ~1; return np.asarray(im.crop((x, 0, x + cw, h)).resize((pw // 8, ph // 8), PIm.BOX), int)
def compare(j, a, b, first_right=0):                                                                     # joined picture against the two photos
    (im, q, e, o, sm) = j; W, H = im.size; pw = W // 2; ck(q is None and e == im.size and sm == (1616, 1080), 'joined file: no clip, size in EXIF, small picture', e, sm)
    ck(W * 2 == H * 3 and not W % 16, 'size', W, H); g = np.asarray(im.resize((W // 8, H // 8), PIm.BOX), int); l, r = g[:, :pw // 8], g[:, pw // 8:]
    x, y = (b, a) if first_right else (a, b); cut = 6 + 3 * pw // 8 // 324
    d = [np.abs(l[:, :-cut] - middle(x[0], pw, H)[:, :-cut]).mean(), np.abs(r[:, cut:] - middle(y[0], pw, H)[:, cut:]).mean(), np.abs(l[:, :-cut] - middle(y[0], pw, H)[:, :-cut]).mean()]
    print('   difference left %.2f right %.2f, to the other photo %.1f' % tuple(d)); ck(max(d[:2]) < 3 < d[2], 'the halves are the middle parts of the two photos')
    m = np.asarray(im.crop((pw - 40, 0, pw + 40, H)), int).mean((0, 2)); k = G('line', 1); ck({0: True, 1: m[24:56].min() > 235, 2: m[24:56].max() < 20}[k], 'separating line', m[[10, 30, 40, 50, 70]].round())
if SCENE != 'sheet':
    c.w32(SETUP, 0x58 << 24 | 0x21 | 0x100 | G('line', 1) << 9 | G('right') << 11 | G('fx') << 12); print('end of the work area', [hex(x) for x in low()], 'possible', call('two_possible'), STATE()); ck(low() == HIGHW, 'official end before')
    call('two_tick'); c.run(150); ck(low() == LOWW, 'end lowered by the tick', STATE())
P = ['4', '2', '6', '3', '5', '1']; n = G('shots', 2)
if SCENE == 'pair':
    seen_ = []
    for k in range(n):
        ARG['pic'] = P[k]; half(c); c.run(200 if not live else 1800)
        seen_.append(shot(nf + k % 2, not G('quick') or k == n - 1)['shown'])
        if G('quick') and k == n - 1: c.run_until(lambda m: closed() >= n * nf + n // 2, 25000); settle()
    ck(seen_ == [2, 3] * (n // 2) + [2] * (n % 2) or G('quick'), 'sign after the exposures', seen_); s = STATE(); ck(s['shown'] == (2 if n % 2 else 1) and s['sent'] == s['written'] == n // 2, 'sign at the end', s)
    f = pictures(); j = [p for p in f]; exp = []
    for k in range(n): exp += ['photo'] + ['joined'] * (k % 2)
    ck(len(j) == len(exp), 'number of files', len(j), len(exp))
    if len(j) == len(exp):
        ph = [f[p] for p, x in zip(j, exp) if x == 'photo']
        if live: ck(all(x[1] for x in ph), 'every photo has its clip')
        for i, p in enumerate(q for q, x in zip(j, exp) if x == 'joined'): compare(f[p], ph[2 * i], ph[2 * i + 1], G('right') ^ (G('turn', 1) in (3, 8))); ck(f[p][3] == ph[2 * i][3], 'orientation of photo 1', f[p][3])
        dated = [x for x in c.stamps if any(x['boxes'])]; print('dates printed', [(x['boxes'], x['size']) for x in dated]); ck(len(dated) == (n if G('stamp') else 0), 'date on the photos', len(dated))
if SCENE == 'lost':
    ARG['pic'] = P[0]; half(c); c.run(200); shot(nf); ck(STATE()['shown'] == 2, 'one is there')
    c.w32(0xC09BBF58 + 0x184, 0xC09CC7F0); call('two_tick'); c.gui(0x7D0FC, c.block(0, 0, 0)); c.run(300); c.write_bytes(0x40000000 | RES + 0x700000, os.urandom(0x100000)); print('   playback', STATE())
    c.w32(0xC09BBF58 + 0x184, 0xC09B8088); call('two_tick'); ck(STATE()['shown'] == 1, 'begins anew after playback has used the memory')
    for k in (1, 2): ARG['pic'] = P[k]; half(c); c.run(200); shot(nf + k - 1)
    f = pictures(); j = list(f); ck(len(j) == 4, 'files', j); compare(f[j[3]], f[j[1]], f[j[2]])
if SCENE == 'large':
    ARG['pic'] = P[0]; half(c); c.run(200); shot(1); c.w8(UI + 0xC9, 0x10); s = STATE(); ck(s['shown'] == 4, 'no 2 in 1 with 50 megapixels: the sign says paused', s)
    if not G('late'): call('two_tick'); c.run(150); ck(low() == HIGHW, 'official end again')
    ARG['pic'] = P[1]; half(c); c.run(200); shot(1); ck(low() == HIGHW, 'official end'); c.w8(UI + 0xC9, 0xE); call('two_tick'); c.run(150); ck(low() == LOWW, 'low again')
    for k in (2, 3): ARG['pic'] = P[k]; half(c); c.run(200); shot(1 + STATE()['have'])
    f = pictures(); print({p: x[0].size for p, x in f.items()}); print(STATE())
half_ = half
def page(done):
    """1 = the page of the finished roll, on which the sheet is made, 0 = photo page"""
    if c.r32(0x61BB10 + 4 * 55): c.w32(0xC09BBF58 + 0x184, c.r32(0x61BB10 + 4 * 55) if done else 0xC09B8088)
def half(c_): page(0); half_(c_)                                 # a half press leads to the photo page
if SCENE == 'sheet':
    N = G('n', 3); size = G('size_', 36); up = G('up', 1); c.w32(SETUP, 0x58 << 24 | 1 | {36: 0, 54: 1, 72: 2}[size] << 2 | 0x20 | up << 6 | G('fx') << 12)
    print('roll_begin ->', call('roll_begin')); c.run(300); c.w8(UI + 0xC9, G('code', 0xE))
    for k in range(N):
        if c.r32(ROLL) & 3 == 2: c.w32(ROLL, c.r32(ROLL) & ~3 | 1)
        ARG['pic'] = P[k % 6]; half(c); c.run(200); shot(nf); print('   numbers', NUMBERS())
    call('roll_end'); c.run(200); before_ = NUMBERS()
    if G('flush'): c.call_gui(0x12200C, limit=20000); c.run(300); print('   finished: box, lock', hex(c.r32(0xC140E790)), hex(c.r32(0xC140E5CC)))
    t1 = c.ms(); page(1); call('sheet_start'); k = 0
    while var('sheet') == 1 and c.ms() - t1 < 60000:
        c.run(50); k += 1
        if G('stop') and var('sheet', 1) >= 1: c.w32((c.o.sym['sheet'] & 0x0FFFFFFF | 0x40000000) + 16, 1)
    print('   sheet: state, done, n, bad =', [var('sheet', i) for i in range(4)], 'after %d ms' % (c.ms() - t1), 'pictures read', decoded); print('   numbers', NUMBERS()); c.run(400)
    ck(var('sheet') == (0 if G('stop') else 2) and (var('sheet', 3) == 0), 'sheet is there' if not G('stop') else 'sheet stopped')
    if G('after', 1): ARG['pic'] = P[5]; half(c); c.run(200); shot(nf); print('   numbers', NUMBERS())
    f = pictures(); j = list(f); print(j); ck(len(j) == N + (0 if G('stop') else 1) + G('after', 1), 'files')
    if not G('stop'):
        im, q, e, o, sm = f[j[N]]; ck(im.size == (5184, 3456) == e and o in (1, None) and sm == (1616, 1080) and not q, 'contact sheet', im.size, e, o, sm)
if SCENE == 'pair' and G('flush'): c.call_gui(0x12200C, limit=20000); c.run(300)
x = COUNT(); ck(x['waiting_photos'] == 0 and x['waiting_bytes'] == 0 and (x['blocks'][0] == x['blocks'][-1] or not c.r32(0xC140E790)), 'nothing waits, all blocks are back', x)
k = c.stacks(); print('stacks', {hex(e): v for e, v in k.items() if e in (0x26A64, 0x121D34, 0x121930, 0x120D0C, 0x7E294)}); print('layouts', lays[-6:])
for t_, s_ in c.marks[-30:]: print('  %8.0f %s' % (t_, s_))
if G('fx'): print('effects', [{k: v for k, v in x.items() if v} for x in c.fxs]); ck(len(c.fxs) == G('nfx', len(c.exps)), 'photos with effects', len(c.fxs), G('nfx', len(c.exps)))
print('RESULT', NM, 'FAIL %d' % bad if bad else 'all ok', '%.0f s' % (time.time() - t0), flush=True)
