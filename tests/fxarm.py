"""src/module/fx.c compiled for the camera, in the function emulator: same bytes as the PC build? instructions? writes only where it may?
python tests/fxarm.py w=5184 h=3888 lines=160 pic=4 grain=2 size=1 leak=1 ... [crop=2912]    (the big picture with `lines` lines only; counts are scaled to h)"""
import collections, struct, time
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import numpy as np
from PIL import Image
import armemu, cc, yuv, fxpic as F
BASE, WORK, SETP, PM, PV, MAIN, VIEW, TH = 0x1600000, 0x41B40000, 0x41690000, 0x41690100, 0x41690200, 0x470B9800, 0x4972B000, 0x49A22800
A = {k: int(v) for k, v in (x.split('=') for x in sys.argv[1:])}; w, h, lines, pic, crop = A.pop('w', 5184), A.pop('h', 3888), A.pop('lines', 160), A.pop('pic', 4), A.pop('crop', 0); t0 = time.time()
o = cc.build(['tests/fxarm.c'], base=BASE, keep=['go', 'size_of_work']); y = o.sym
ph = 1080 if h >= 1700 else h if h < 480 else 480; pw = (ph * (crop or w) // h + 8) & ~15; tw = min(160, 120 * (crop or w) // h & ~3); th = min(120, 160 * h // (crop or w))
a = yuv.words(Image.fromarray(np.asarray(yuv.photo(pic, w, h))[::max(1, h // lines)][:lines])); b = yuv.words(yuv.photo(pic, pw, ph)); t = np.zeros((120, 80), '<u4'); lines = a.shape[0]; cw = crop or w; x = (w - cw) // 2 & ~1
e = armemu.Emu(); e.max_insn = 1 << 40; e.load(BASE, o.data); e.pc = 0; e.call(y['size_of_work']); size = e.r[0]
for i, (n, _) in enumerate(F.Set._fields_): e.w32(SETP + 4 * i, A.get(n, 0))
e.write_bytes(MAIN, a.tobytes()); e.write_bytes(VIEW, b.tobytes())
for p, v in ((PM, (MAIN + 2 * x, cw, lines, w // 2)), (PV, (VIEW, pw, ph, pw // 2))): [e.w32(p + 4 * i, q) for i, q in enumerate(v)]
other = collections.Counter(); low = [1 << 32]; marks = []
def lw(at, sz, v, pc):
    if MAIN <= at < MAIN + 2 * w * lines or VIEW <= at < VIEW + 2 * pw * ph or TH <= at < TH + 38400 or WORK <= at < WORK + size: return
    if at >> 20 == 0xF00: low[0] = min(low[0], at)
    else: other['%x from %x' % (at >> 8 << 8, pc)] += 1
names = {y[n]: n for n in ('fx_picture', 'noise_make', 'tone_make', 'spots', 'blur') if n in y}
for v, n in names.items(): e.code_hooks[v] = lambda m, n=n: marks.append((n, m.icount))
top = []; e.code_hooks[y['go']] = lambda m: top.append(m.r[13]); e.log_w = lw; e.watch = dict(without=[(MAIN, MAIN + 2 * w * lines), (VIEW, VIEW + 2 * pw * ph), (TH, TH + 38400), (WORK, WORK + size)]); n0 = e.icount
e.call(y['go'], WORK, SETP, PM, PV, TH, tw, th); marks.append(('end', e.icount)); f = lambda at, hh, ww: np.frombuffer(e.read_bytes(at, 2 * ww * hh), '<u4').reshape(hh, ww // 2)
F.run(a, b, t, tw, th, crop=(x, 0, cw, lines), **{k: v for k, v in A.items()}); diff = [int((p != q).sum()) for p, q in zip((a, b, t), (f(MAIN, lines, w), f(VIEW, ph, pw), f(TH, 120, 160)))]
seg = [(p[0], q[1] - p[1]) for p, q in zip(marks, marks[1:])]; ip = [i for i, s in enumerate(seg) if s[0] == 'fx_picture']; M = seg[ip[0]][1] if ip else 0; per = M / (cw * lines); rest = marks[-1][1] - n0 - M
print('%s %s %dx%d%s: code %d, work %d (to C%07X), stack %d; %.2f instructions per pixel, %.1f M for the picture + %.1f M besides = %.2f s at 150 a us; different words %s, other writes %s; real %.0f s' % ('  ok  ' if diff == [0, 0, 0] and not other else '  FAIL',
      ' '.join('%s=%s' % q for q in A.items()), w, h, ' cut to %d' % crop if crop else '', len(o.data), size, 0x1B40000 + size, top[0] - low[0], per, per * cw * h / 1e6, rest / 1e6, (per * cw * h + rest) / 150e6, diff, dict(other.most_common(4)), time.time() - t0))
print('       ', ' '.join('%s %.2fM' % (s, c / 1e6) for s, c in seg))
