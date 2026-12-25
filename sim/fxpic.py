"""src/module/fx.c on the PC (same source as in the module) on the test photographs.
python sim/fxpic.py sheet NAME pic=4 w=2592 h=1944 [night=1] "grain=2 size=1" "leak=1 seed=3" ...     one picture per set, side by side -> work/test/fx_NAME.jpg"""
import ctypes, hashlib, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import numpy as np
from PIL import Image
import pcbuild, yuv
class Set(ctypes.Structure): _fields_ = [(n, ctypes.c_uint) for n in 'grain size leak hal vig glow old seed top'.split()]
class Pic(ctypes.Structure): _fields_ = [('at', ctypes.c_void_p), ('w', ctypes.c_int), ('h', ctypes.c_int), ('line', ctypes.c_int)]
_d = None
def lib():
    global _d
    if _d is None:
        n = 'fx5_' + hashlib.sha1(open('src/module/fx.c', 'rb').read()).hexdigest()[:10]; p = os.path.join(pcbuild.cc.CACHE, 'dll', n + '_0.dll')
        _d = ctypes.CDLL(p) if os.path.exists(p) else pcbuild.dll(n, ['src/module/fx.c'], ['-Wno-misleading-indentation'])
    return _d
def run(words, view, thumb, tw, th, crop=None, **o):
    """in place; crop = (x, y, w, h) in pixels of the main picture"""
    d = lib(); k = np.zeros(d.fx_size() + 256, np.uint8); k[-256:] = 0x5A; s = Set(**{n: o.get(n, 0) for n, _ in Set._fields_}); H, W = words.shape; x, y, w, h = crop or (0, 0, 2 * W, H)
    m = Pic(words.ctypes.data + 4 * (y * W + x // 2), w, h, W); v = Pic(view.ctypes.data, view.shape[1] * 2, view.shape[0], view.shape[1])
    d.fx_pc(ctypes.c_void_p(k.ctypes.data), ctypes.byref(s), ctypes.byref(m), ctypes.byref(v), ctypes.c_void_p(thumb.ctypes.data), tw, th); assert (k[-256:] == 0x5A).all(), 'wrote behind the work memory'
def lamps(im, k=3):
    """a night scene for the halation: the photo made dark, with lamps"""
    a = np.asarray(im).astype(np.float32) / 255; h, w = a.shape[:2]; a = a ** 1.5 * 0.42
    rng = np.random.default_rng(k); yy, xx = np.mgrid[0:h, 0:w]
    for i in range(9):
        x, y, r = rng.uniform(.05, .95) * w, rng.uniform(.04, .5) * h, rng.uniform(.004, .016) * w
        d = np.hypot(xx - x, yy - y); m = np.clip((r - d) / (w * .0012) + .5, 0, 1)[..., None]; a = a * (1 - m) + np.array([1, .98, .9]) * m
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
if __name__ == '__main__':
    if 1:
        name = sys.argv[2]; A = dict(x.split('=') for x in sys.argv[3:] if ' ' not in x and x.split('=')[0] in ('pic', 'w', 'h', 'night', 'cols', 'width')); sets = [x for x in sys.argv[3:] if x.split('=')[0] not in A]
        w, h, pic = int(A.get('w', 5184)), int(A.get('h', 3888)), int(A.get('pic', 4)); pw, ph = (1440, 1080) if h >= 1700 else (640, 480)
        f = (lambda x, y: lamps(yuv.photo(pic, x, y))) if A.get('night') else (lambda x, y: yuv.photo(pic, x, y)); src = [yuv.words(f(w, h)), yuv.words(f(pw, ph)), yuv.words(f(160, 120))]; out = []
        for o in sets:
            q = {k: int(v) for k, v in (y.split('=') for y in o.split())}; b = [x.copy() for x in src]
            if q: run(b[0], b[1], b[2], 160, 120, **q)
            out.append(yuv.picture(b[0], w, h).convert('RGB'))
        n = int(A.get('cols', 3)); W = int(A.get('width', 620)); H = W * h // w; s = Image.new('RGB', (n * (W + 6), (len(out) + n - 1) // n * (H + 6)), (128, 128, 128)); [s.paste(i.resize((W, H), Image.LANCZOS), (k % n * (W + 6), k // n * (H + 6))) for k, i in enumerate(out)]; s.save('work/test/fx_%s.jpg' % name, quality=92)
        c = Image.new('RGB', (n * 626, (len(out) + n - 1) // n * 426)); [c.paste(i.crop((w * 45 // 100, h * 35 // 100, w * 45 // 100 + 620, h * 35 // 100 + 420)), (k % n * 626, k // n * 426)) for k, i in enumerate(out)]; c.save('work/test/fx_%s_100.png' % name)
