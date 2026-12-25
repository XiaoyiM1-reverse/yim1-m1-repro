"""python tests/small.py : effects in small pictures (preview, thumbnail, 3 megapixels, VGA), PC build of src/module/fx.c
grain: about as long across as down, also with expired film; thumbnail: the whole picture, not only its upper part"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import numpy as np, fxpic as F, yuv
from PIL import Image
bad = 0
def say(ok, *t):
    global bad; bad += not ok; print('  ok  ' if ok else '  FAIL', *t, flush=True)
def y_of(W): h, w = W.shape; y = np.empty((h, 2 * w), np.float32); y[:, 0::2] = W >> 16 & 255; y[:, 1::2] = W & 255; return y
g = 0x80808080
for name, (w, h, pw, ph) in dict(p20=(5184, 3888, 1440, 1080), p3=(2048, 1536, 640, 480), vga=(640, 480, 640, 480)).items():
    for o in (dict(grain=2), dict(old=2), dict(old=2, grain=2)):
        W = np.full((h, w // 2), g, '<u4'); v = np.full((ph, pw // 2), g, '<u4'); t = np.full((120, 80), g, '<u4'); F.run(W, v, t, 160, 120, seed=3, size=1, **o)
        for n, p in (('photo', W), ('preview', v)):
            y = y_of(p)[:400, :600]; y = y - y.mean(); s = (y * y).mean(); c = lambda dy, dx: float((y[dy:, :y.shape[1] - dx] * y[:y.shape[0] - dy, dx:]).mean() / s)
            a, d = [sum(max(0, c(*(k, 0)[::e])) for k in (1, 2, 3, 4)) for e in (-1, 1)]
            say(0.6 < (a + .5) / (d + .5) < 1.67, '%-4s %-24s %-8s spread %4.1f  length across %.2f  down %.2f' % (name, o, n, s ** .5, a, d))
out = Image.new('RGB', (670, 860), (90, 90, 90)); y = 0
for w, h, pw, ph, tw, th in [(3200, 2128, 1616, 1080, 160, 106), (1920, 1280, 624, 416, 160, 106), (3200, 2400, 1440, 1080, 160, 120), (3200, 1808, 1920, 1080, 160, 90), (1920, 1080, 640, 360, 160, 90), (1440, 1440, 480, 480, 120, 120), (640, 480, 640, 480, 160, 120)]:
    W, V = yuv.words(yuv.photo(4, w, h)).copy(), yuv.words(yuv.photo(4, pw, ph)).copy(); T = np.full((120, 80), 0x80008000, '<u4'); F.run(W, V, T, tw, th, seed=5, hal=2)
    a = np.asarray(yuv.picture(V.copy(), pw, ph).convert('L').resize((tw, th), Image.BOX), np.float32); x = (160 - tw) // 2
    b = np.asarray(yuv.picture(T.copy(), 160, 120).convert('L'), np.float32)[:th, x:x + tw]; e = float(np.abs(a - b).mean()); r = float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
    say(r > .92, 'thumbnail of %dx%d from %dx%d: %dx%d, mean difference %.1f, correlation %.3f' % (w, h, pw, ph, tw, th, e, r)); say((T[th:] == 0x80008000).all(), 'nothing below the picture')
    if y < 848: out.paste(yuv.picture(V.copy(), pw, ph).convert('RGB').resize((tw * 2, th * 2), Image.BOX), (0, y)); out.paste(yuv.picture(T.copy(), 160, 120).convert('RGB').resize((320, 240), 0), (330, y)); y += 212
out.save('work/test/small.png'); print('RESULT small', 'FAIL %d' % bad if bad else 'all ok')
