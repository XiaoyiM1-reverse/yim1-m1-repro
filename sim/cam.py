"""Whole simulated camera with the flashed file 3.2-f2, the module with the date on the card, a real photograph in front of the lens and a JPEG hardware that reads the memory.
python sim/cam.py NAME [size=0xE] [asp=0] [raw=0] [burst=0] [turn=1] [pic=4] [on=1] [mod=1] [live=0] [clock=1] [out=folder] ...
What stands in for hardware: image processor = writes the photograph into the two places and sizes the official request names, in the order of samples that the official pictures have;
scaler and memory copy = really scale and copy what their requests say; JPEG = PIL encodes what stands in memory at the source address.  Everything else is the official program and the module.
Reports for every photo: what has changed in the memory of the three pictures between the start of stamp_photo and 121388, EXIF data of the file. (Only the three pictures are
compared here; photo_check.py compares the decoded files.)"""
import calendar, collections, hashlib, importlib, os, struct, sys, time, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
ROOT += '/'
NAME = sys.argv[1] if len(sys.argv) > 1 and '=' not in sys.argv[1] else 'run'
ARG = dict(a.split('=') for a in sys.argv[1:] if '=' in a); sys.argv[1:] = []
G = lambda k, d=0: int(ARG.get(k, str(d)), 0)
import io as _io
import numpy as np
from PIL import Image as PIm
import yuv
from photo_check import parts

# ---------------------------------------------------------------------------------------------- JPEG hardware reads the memory
class Jpeg:
    log = []
    @staticmethod
    def encode(m, w, h, qual, src, mx):
        im = yuv.picture(m.read_bytes(src, 2 * w * h), w, h); f = _io.BytesIO(); im.save(f, 'JPEG', quality=min(qual, 95), subsampling=1)
        d = f.getvalue(); Jpeg.log.append((w, h, src, qual, len(d))); print('%8.1f JPEG hardware: %dx%d from %x quality %d -> %d bytes%s' % (m.ms(), w, h, src, qual, len(d), '  TOO LONG for %x' % mx if 0 < mx < len(d) else '')); return d
p = ROOT + 'sim/camera.py'; s = open(p, encoding='utf-8').read()
def put(a, b):
    global s
    assert s.count(a) == 1, a; s = s.replace(a, b)
put('d = b"\\xff\\xd8" + struct.pack("<IIHH", k, 0, w, h) + blk * ((n - 16) // 32) + b"\\xff\\xd9"', 'd = _J.encode(m, w, h, qual, src, mx)')
put('if len(d) <= mx or nf < 0:', 'if len(d) <= mx:')                              # photos may be too long, too: the official program then tries a lower quality
put('if len(d) > mx and nf >= 0:\n                    struct.pack_into("<2I", r, 8, mx + 1, 1)', 'if len(d) > mx:\n                    struct.pack_into("<2I", r, 8, len(d) if nf < 0 else mx + 1, 0 if nf < 0 else 1)')
# (the real driver, 2D0824: length from the hardware to +8, error word +C = 0; the caller, 2BD7B0, sees length > room and repeats with a lower quality)
put('nf, d, us = content(m, w, h, mx, qual, src)', 'nf, d, us = content(m, w, h, mx, qual, src); print("         target %x room %x" % (dst, mx)) if nf < 0 else None')
put('job["data"][0][0x35] = 92', 'job["data"][0][0x35] = _J.search')
Jpeg.search = G('search', 92)
cam = types.ModuleType('camera'); cam.__file__ = p; cam._J = Jpeg; sys.modules['camera'] = cam; exec(compile(s, p, 'exec'), cam.__dict__)
import camsim as S
from camsim import *

words = lambda m, a, n: struct.unpack('<%dI' % n, m.read_bytes(a, 4 * n))
NOW = (2026, 12, 22, 21, 34, 56)
if 'date' in ARG: NOW = tuple(int(x) for x in ARG['date'].split('-')) + (21, 34, 56)
OUT = ARG.get('out', os.environ.get('CAMOUT', 'work/test')); os.makedirs(OUT, exist_ok=True)
PICS, FRAMES = [], []


def rd(m, a, w, h, line=None):
    line = line or w
    return np.frombuffer(m.read_bytes(0x40000000 | a, 2 * line * h), '<u4').reshape(h, line // 2)


def wr(m, a, arr):
    m.write_bytes(0x40000000 | a, arr.astype('<u4').tobytes())


def hardware(c):
    """image processor, scaler, memory copy: work on the simulated memory"""
    ch, st = c.code_hooks, {}
    c.nshot = 0
    def isp_in(m): st['q'] = words(m, m.r[0], 0x4C); st['who'] = m.r32(CUR)
    def isp_out(m):
        w = st['q']; h = lambda o: w[o // 4] >> (8 * (o & 3)) & 0xFFFF
        k = (G('pic', 4) + c.nshot) % 9 if G('burst') else G('pic', 4); c.nshot += 1
        for a, x, y in ((w[3] << 2, h(0x2C), h(0x2E)), (w[2] << 2, h(0x34), h(0x36))):
            wr(m, a, yuv.words(yuv.photo(k, x, y, G('turn', 1)))); print('%8.1f image processor: picture %d into %x %dx%d' % (m.ms(), k, a, x, y))
        c.dcache.clear() if False else None
    ch[0x2BE848] = isp_in; ch[0x1204A8] = isp_out
    def scale(m):
        r = m.r[0]; w = words(m, r, 12); g = words(m, r + 0x30, 6)
        sw, sh, cw, chh, cx, cy, ow, oh, right, left = w[2:12]
        src = rd(m, w[0] << 2, sw, sh)
        cw, chh = cw or sw, chh or sh; cut = src[cy:cy + chh, cx // 2:(cx + cw) // 2]
        def put_to(a, ow, oh, l, rr):
            if (cw, chh) == (ow, oh): o = cut
            else:
                y, cb, cr = yuv.planes(cut.copy(), cw, chh); f = lambda q, x: np.asarray(PIm.fromarray(q).resize((x, oh), PIm.BOX if x * 2 < q.shape[1] else PIm.BILINEAR)).astype(np.uint32)
                Y, B, R = f(y, ow), f(cb, ow // 2), f(cr, ow // 2); o = B << 24 | Y[:, 0::2] << 16 | R << 8 | Y[:, 1::2]
            line = l + ow + rr
            if line == ow: wr(m, a, o)
            else:
                q = rd(m, a, line, oh).copy(); q[:, l // 2:(l + ow) // 2] = o; wr(m, a, q)
        cut = cut.copy(); put_to(w[1] << 2, ow, oh, left, right)
        if g[1]:                                                                        # second output, equal gaps on both sides
            put_to(g[2] << 2, g[3], g[4], g[5], g[5])
        c.nscale = getattr(c, 'nscale', 0) + 1
    ch[0x2C9BD4] = scale
    def copy(m):                                                                        # 19526C: start of a memory copy {from, to, bytes}; done at once
        a, b, n = words(m, m.r[0], 3)
        if n: m.write_bytes(0x40000000 | b & 0x1FFFFFFF, m.read_bytes(0x40000000 | a & 0x1FFFFFFF, n))
        c.ncopy = getattr(c, 'ncopy', 0) + 1; m.r[0] = 0
        return True
    if G('nocopy'): return
    c.replace(0x19526C, copy, 'memory copy: done at once')
    c.replace(0x19533C, lambda m: (m.r.__setitem__(0, 0), True)[1], 'memory copy: wait for the end')


def watch(c):
    """memory of the three pictures before and after stamp_photo"""
    c.stamps = []; cur = {}
    if 'o' not in c.__dict__ or 'stamp_photo' not in c.o.sym: return
    def pics(m, r):
        out = []
        for o in (0xBF0, 0xC70, 0xCF0):
            a, f, z, w, h = words(m, r + o, 5); line = 160 if o == 0xCF0 else w; hh = 120 if o == 0xCF0 else h
            out.append((a, w, h, line, np.frombuffer(m.read_bytes(a, 2 * line * hh), '<u4').reshape(hh, line // 2).copy()))
        return out
    def before(m): cur.update(p=pics(m, m.r[0]), rec=m.r[0], t=m.icount, us=m.now(), low=m.r[13])
    def after(m):
        if 'p' not in cur: return
        r = cur['rec']; info = m.r32(r + 0xA50); res = dict(turn=m.r32(info + 0xB2C), clock=m.r32(info), insn=m.icount - cur['t'], ms=(m.now() - cur['us']) / 1000, boxes=[], size=[])
        for (a, w, h, line, b), (_, _, _, _, n) in zip(cur['p'], pics(m, r)):
            y, x = np.where(b != n); res['size'].append((a, w, h)); off = (line - w) // 2
            res['boxes'].append((int(x.min()) * 2 - off, int(y.min()), int(x.max()) * 2 + 2 - off, int(y.max()) + 1) if len(y) else None)
        res['pics'] = [q[4] for q in cur['p']]; c.stamps.append(res); cur.clear()
        print('%8.1f stamp_photo: orientation %d, %d instructions, %.1f ms, changed %s of %s' % (m.ms(), res['turn'], res['insn'], res['ms'], res['boxes'], [(hex(a), w, h) for a, w, h in res['size']]))
    c.code_hooks[c.o.sym['stamp_photo']] = before; c.code_hooks[0x121388] = after


def main():
    t0 = time.time()
    if G('mod', 1) == 1:
        import build_module
        S.MOD = build_module.cached()                                            # mod=0: only the flashed program
    c, old = S.begin(mod=bool(G('mod', 1)))
    if not G('live'): c.w32(0xC1411084, 0x46464F4C)
    if G('on', 1): c.w32(0xC141108C, 0x45544144)
    if 'word' in ARG: c.w32(0xC141108C, G('word'))
    c.w8(UI + 0xC9, G('size', 0xE)); c.w8(0xC14011CC, G('asp')); c.w8(0xC14C7D62, G('asp')); c.w8(CAM + 0x24, G('raw')); c.w8(UI + 0xBF, 1 if G('burst') else 0)
    if G('clock', 1):
        def clock(m): m.r[0] = calendar.timegm(NOW); return True
        c.hooks[0x109EE8] = clock
    c.w8(0xC140118E, 1)
    def pos(m): m.r[0] = G('turn', 1); return True
    c.hooks[0x125EBC] = pos
    hardware(c)
    half(c); c.run(G('wait', 2200 if G('live') else 500)); watch(c)
    if G('burst'): press(c); c.run(G('hold', 700)); release(c)
    else: photo(c)
    n = 2 if G('raw') == 2 else 1
    try: c.run_until(lambda m: sum(s.startswith('photo file is closed') for _, s in m.marks) >= len(m.exps) * n and not (G('live') and any(k[0] for k in m.clips())), 20000)
    except Exception as e: print('STOPPED', repr(e)[:300]); S.OPT['bad'] = 1
    c.run(50)
    r, t = files(c); print('card problems', r.problems[:3], 'errors', c.errors[:3], 'hardware JPEG', Jpeg.log)
    for k, p in enumerate(q for q in sorted(t) if q not in old):
        d = r.read(t[p]); fn = '%s/%s_%s' % (OUT, NAME, p.split('/')[-1]); open(fn, 'wb').write(d)
        print('file', p, len(d), hashlib.sha256(d).hexdigest()[:16], '->', fn)
        if p.endswith('JPG'):
            e, th, pv = parts(d); print('   EXIF', e, 'thumbnail', len(th or b''), 'preview', len(pv or b''))
    if c.stamps:
        import pickle
        pickle.dump([{k: v for k, v in s.items() if k != 'pics'} for s in c.stamps], open('%s/%s.pkl' % (OUT, NAME), 'wb'))
    st = c.stacks(); print('stacks', {hex(e): v for e, v in st.items() if e in (0x121D34, 0x121930, 0x120D0C, 0x7E294)})
    for t_, s_ in c.marks:
        if t_ >= (c.exps[0] if c.exps else 0) - 1: print('  %8.0f %s' % (t_ - c.exps[0], s_))
    print('RESULT', NAME, 'FAIL' if S.OPT.get('bad') or c.errors else 'ok', 'real %.0f s' % (time.time() - t0))
    return c


if __name__ == '__main__': main()
