"""Files of cam.py with the date against the same photo without it.   python sim/photo_check.py work/test WITH WITHOUT [save=NAME]   (names of two cam.py runs)
Decodes main picture, preview (end of the file) and EXIF thumbnail of every photo: differences only inside the box of the date (JPEG blocks of 16 x 8 pixels), date fields and orientation equal,
the header without the lengths equal.  save: whole picture and crop, turned the way a viewer turns it by the EXIF orientation, into work/test/"""
import glob, io, os, pickle, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import numpy as np
from PIL import Image, ImageOps


def exif(d):
    """orientation, the three times"""
    i = d.find(b'Exif\0\0'); t = i + 6; e = '<' if d[t:t + 2] == b'II' else '>'; U = lambda f, o: struct.unpack_from(e + f, d, t + o)[0]; r = {}
    def ifd(o):
        for k in range(U('H', o)):
            p = o + 2 + 12 * k; tag, ty, n, v = U('H', p), U('H', p + 2), U('I', p + 4), U('I', p + 8)
            if tag == 0x112: r['orient'] = U('H', p + 8)
            if tag in (0x132, 0x9003, 0x9004): r[hex(tag)] = d[t + v:t + v + n - 1].decode()
            if tag == 0x8769: ifd(v)
    ifd(U('I', 4)); return r


def parts(d):
    e = exif(d); i = d.find(b'Exif\0\0') + 6; E = '<' if d[i:i + 2] == b'II' else '>'; U = lambda f, q: struct.unpack_from(E + f, d, i + q)[0]
    ifd = U('I', 4); nxt = U('I', ifd + 2 + 12 * U('H', ifd)); t = {U('H', nxt + 2 + 12 * k): U('I', nxt + 2 + 12 * k + 8) for k in range(U('H', nxt))}
    th = d[i + t[0x201]:i + t[0x201] + t[0x202]]; k = d.find(b'MPF\0'); b = k + 4; M = '<' if d[b:b + 2] == b'II' else '>'; V = lambda f, q: struct.unpack_from(M + f, d, b + q)[0]; q = V('I', 4); pv = None
    for j in range(V('H', q)):
        if V('H', q + 2 + 12 * j) == 0xB002: a = V('I', q + 2 + 12 * j + 8); pv = d[b + V('I', a + 24):][:V('I', a + 20)]
    return e, th, pv


def ycc(b):
    im = Image.open(io.BytesIO(b)); im.draft('YCbCr', im.size); im.load(); return np.asarray(im if im.mode == 'YCbCr' else im.convert('YCbCr')), Image.open(io.BytesIO(b)).info


def main():
    F, on, off = sys.argv[1:4]; A = dict(a.split('=') for a in sys.argv[4:]); bad = other = 0
    st = pickle.load(open('%s/%s.pkl' % (F, on), 'rb'))
    fo, ff = (sorted(glob.glob('%s/%s_P*.JPG' % (F, n))) for n in (on, off))
    print('files', len(fo), len(ff), 'stamps', len(st))
    for k, (a, b) in enumerate(zip(fo, ff)):
        da, db = open(a, 'rb').read(), open(b, 'rb').read(); ea, ta, pa = parts(da); eb, tb, pb = parts(db); s = st[k]
        ok = ea == eb and ea['orient'] == s['turn']; bad += not ok; print(os.path.basename(a), 'EXIF equal' if ea == eb else 'EXIF DIFFERS', ea, 'orientation used', s['turn'])
        for name, x, y, box, size in zip(('main', 'preview', 'thumbnail'), (da, pa, ta), (db, pb, tb), s['boxes'], s['size']):
            (p, _), (q, _) = ycc(x), ycc(y); qa, qb = (sum(Image.open(io.BytesIO(z)).quantization[0]) for z in (x, y))
            if qa != qb: other += 1; print('  %-9s %dx%d NOT COMPARABLE: the official program chose another quality (quantiser sum %d with, %d without date)' % (name, p.shape[1], p.shape[0], qa, qb)); continue
            d = (p != q).any(2); w = p.shape[1]; o = (w - size[1]) // 2
            g = (max(0, (box[0] + o) // 16 * 16 - 16), box[1] // 8 * 8, (box[2] + o + 15) // 16 * 16 + 16, (box[3] + 7) // 8 * 8)      # one block more to the sides: the decoder smooths the colour across blocks
            n = int(d.sum()); out = d.copy(); out[g[1]:g[3], g[0]:g[2]] = False; r = int(out.sum()); bad += r > 0 or n == 0
            print('  %-9s %dx%d changed box %s, %d pixels differ, %d of them outside of its JPEG blocks, largest step there %d' % (name, p.shape[1], p.shape[0], box, n, r, int(np.abs(p.astype(int) - q)[out].max()) if r else 0))
        if 'save' in A:
            im = ImageOps.exif_transpose(Image.open(a)).convert('RGB'); w, h = im.size; m = min(w, h); n = 'work/test/%s%s' % (A['save'], '' if len(fo) == 1 else '_%d' % k)
            q = im.copy(); q.thumbnail((1400, 1400), Image.LANCZOS); q.save(n + '.jpg', quality=90); im.crop((int(w - .24 * m), int(h - .12 * m), w, h)).save(n + '_crop.png')
            pv = Image.open(io.BytesIO(pa)); ex = Image.Exif(); ex[274] = ea['orient']; turn = lambda z: z.transpose({1: None, 3: Image.ROTATE_180, 6: Image.ROTATE_270, 8: Image.ROTATE_90}[ea['orient']]) if ea['orient'] != 1 else z
            pv = turn(pv.convert('RGB')); w, h = pv.size; m = min(w, h); pv.crop((int(w - .24 * m), int(h - .12 * m), w, h)).save(n + '_preview.png'); turn(Image.open(io.BytesIO(ta)).convert('RGB')).save(n + '_thumb.png')
    print('CHECK', on, 'FAIL' if bad or len(fo) != len(ff) or not fo else 'ok' if not other else 'ok, but %d pictures not comparable' % other)


if __name__ == '__main__': main()
