"""cam.py with picture hardware that also knows cut-outs and mirrored scaling; read by tests/cam_roll.py and tests/cam_two.py.
JPEG stand-in of this script honours line length, gap and start of the cut-out exactly as the registers of 27F5E8 are computed; the scaler stand-in also mirrors."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
ROOT += '/'; os.environ.setdefault('CAMOUT', 'work/test')
src = open('sim/cam.py', encoding='utf-8').read()
def put(a, b, n=1):
    global src
    assert src.count(a) == n, (src.count(a), a); src = src.replace(a, b)
put("im = yuv.picture(m.read_bytes(src, 2 * w * h), w, h); f = _io.BytesIO()", "im = _jcut(m, w, h, src); f = _io.BytesIO()")
put("class Jpeg:\n", '''def _jcut(m, w, h, src):
    C = m.cblk; gap, x, y = C[2], C[11], C[12]; line = w + gap + x                 # 27F5E8: line register = (C[0] + C[2] + C[11]) / 2, start = source / 4 + C[11] / 2 + C[12] * line / 2
    if gap or x or y: print('%8.1f JPEG hardware: cut-out %dx%d at %d,%d of lines of %d pixels' % (m.ms(), w, h, x, y, line))
    a = np.frombuffer(m.read_bytes(src, 2 * line * (y + h)), '<u4').reshape(y + h, line // 2)[y:, x // 2:(x + w) // 2]
    return yuv.picture(a.copy(), w, h)
class Jpeg:
''')
put("def put_to(a, ow, oh, l, rr):\n", "def put_to(a, ow, oh, l, rr, flip=0):\n")
put("            line = l + ow + rr\n", "            if flip & 1: o = o[:, ::-1]; o = o & 0xFF00FF00 | (o & 0xFF) << 16 | o >> 16 & 0xFF\n            if flip & 2: o = o[::-1]\n            line = l + ow + rr\n")
put("put_to(w[1] << 2, ow, oh, left, right)\n", "put_to(w[1] << 2, ow, oh, left, right, m.r32(r + 0x4C)); print('%8.1f scaler (%s): %x %dx%d of %dx%d at %d,%d -> %x %dx%d gaps %d %d flip %d%s' % (m.ms(), m.who(), w[0] << 2, cw, chh, sw, sh, cx, cy, w[1] << 2, ow, oh, left, right, m.r32(r + 0x4C), ' + second %x %dx%d gap %d' % (g[2] << 2, g[3], g[4], g[5]) if g[1] else ''))\n")
put("if __name__ == '__main__': main()", "")
G_ = dict(__file__=ROOT + 'sim/cam.py', __name__='cam'); exec(compile(src, 'cam.py', 'exec'), G_); globals().update({k: v for k, v in G_.items() if k[:2] != '__'})
import hashlib, time
