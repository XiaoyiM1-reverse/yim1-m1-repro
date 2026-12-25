# the program 3.2-f2 (build/3_live) as the camera unpacks it, as an Image for the emulator; kept in work/cache.   f2image.py ADDRESS [COUNT] = listing
import hashlib, os, sys, pickle, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE]
from m1img import Image
FW = os.environ.get('M1_FIRMWARE') or os.path.join(ROOT, 'build', '3_live', 'firmware.bin')
_s = {}
def segs():
    if _s: return _s
    b = open(FW, 'rb').read(); p = os.path.join(ROOT, 'work', 'cache', 'f2_%s.pkl' % hashlib.sha256(b).hexdigest()[:24])
    if os.path.exists(p): _s.update(pickle.load(open(p, 'rb'))); return _s
    import m1codec as mc, m1patch as mp
    fw = mc.Firmware(b)
    s = {n: bytes(mp.Stream(n, bytes(fw.stream(n))).raw) for n in ('text', 'rodata', 'data')}
    s['nd1'] = bytes(fw.rec('ND1').body)
    os.makedirs(os.path.dirname(p), exist_ok=True); q = p + '.%d' % os.getpid()
    with open(q, 'wb') as f: pickle.dump(s, f)
    try: os.replace(q, p)
    except PermissionError: os.remove(q)
    _s.update(s); return _s
def image():
    s = segs(); return Image({k: v for k, v in s.items() if k != 'nd1'})
def nd1(): return segs()['nd1'][:0x400E00]
def dis(im, a, n, out=print):
    for i in range(n):
        w = im.u32(a + 4 * i); d = list(im.arm.disasm(struct.pack('<I', w), a + 4 * i))
        t = '%s %s' % (d[0].mnemonic, d[0].op_str) if d else '.word'
        if d and d[0].mnemonic.startswith('ldr') and '[pc' in d[0].op_str:
            o = w & 0xFFF; x = a + 4 * i + 8 + (o if w >> 23 & 1 else -o); v = im.u32(x); t += '   ; =%#x' % v if v is not None else ''
        out('%08x  %08x  %s' % (a + 4 * i, w, t))
if __name__ == '__main__':
    im = image(); dis(im, int(sys.argv[1], 16), int(sys.argv[2]) if len(sys.argv) > 2 else 40)
