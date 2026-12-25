"""the whole module on the flashed program in the screen emulator of scr.py: loaded and started by its own begin()"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import struct
from scr import *
LOW = 0x015DA000
def built():
    import build_module; return build_module.cached()
ROLL, FIRST, LAST, SETUP = 0xC1411090, 0xC1411098, 0xC14110A0, 0xC141107C
ASPECT, FORMAT, COPY = 0xC14011CC, 0xC1401190, 0xC150B39C
class Mod(Scr):
    def __init__(self, lang='CHS', words=None, module=True):
        super().__init__(lang); e = self.e; S = self.S = {}
        if module:                                       # False: the program in the flash alone
            self.f, self.o = built(); S = self.S = self.o.sym
            for v in (0, 0x40000000, 0xC0000000): e.write_bytes(v | LOW, self.f)
            e.write_bytes(self.o.vars, b'\xA5' * self.o.varsz); e.alias(); e.dcache.clear()
        self.jobs = []; self.files = {}; self.store = []; self.slot = 1; self.now = 5000; self.clock = 1797984000; self.card = 1; self.net = 0; self.props = {}; self.view = None; self.packets = 0; self.no_write = False
        def r0(f): return lambda m: (m.r.__setitem__(0, f(m) & 0xFFFFFFFF), True)[1]
        def job(m): self.jobs.append((m.r[0], m.read_bytes(m.r[1], m.r[2]))); self.log.append(('JOB', '%x' % m.r[0], '')); return 1
        s = lambda m, a: m.read_bytes(a, 40).split(b'\0')[0].decode('latin1')
        def fopen(m):
            p, md = s(m, m.r[1]), m.r[2]; self.store.append('open %s %d' % (p, md))
            if p not in self.files or self.card != 1: return 1
            if md == 3 and isinstance(self.files[p], bytes): self.files[p] = bytearray(self.files[p])
            m.w32(m.r[0], 0x77); self.cur = p; self.pos = 0; return 0
        def fwrite(m):
            chunk = m.read_bytes(m.r[1], m.r[2])
            if isinstance(self.files[self.cur], bytearray): self.files[self.cur].extend(chunk)
            else: self.files[self.cur] += chunk
            m.w32(m.r[0] + 12, m.r[2]); m.w32(m.r[3], 0); return 0
        def fseek(m): self.pos = m.r32(m.r[0] + 4); return 0
        def fread(m):
            b = self.files[self.cur][self.pos:self.pos + m.r[2]]; m.write_bytes(m.r[1], b); m.w32(m.r[0] + 12, len(b)); self.pos += len(b); return 0
        def fclose(m):
            cur = getattr(self, 'cur', None)
            if cur in self.files and isinstance(self.files[cur], bytearray): self.files[cur] = bytes(self.files[cur])
            return 0
        def whole(m):
            if self.card != 1 or self.no_write: return 0
            self.files[s(m, m.r[0])] = bytes(m.read_bytes(m.r[1], m.r[2])); return 1
        def packet(m):
            g = lambda o: m.r16(m.r[0] + o)
            self.view = tuple(g(o) for o in (0x6C, 0x6E, 0x68, 0x6A, 0x7E, 0x80, 0x7A, 0x7C)); self.packets += 1; return 0
        # NAND low-level stubs so firmware's real block device layer (0x312280 / 0x312238) runs
        self.nand_ptbl = bytearray(open(os.path.join(ROOT, 'img', 'ptbl.bin'), 'rb').read())
        self.nand_ipl = bytearray(open(os.path.join(ROOT, 'img', 'ipl.bin'), 'rb').read())
        self.nand_sectors = {}
        self.nand_fail = None
        for lba, tag in ((0x200, b'BOOT_SIM_HDR\x00\x01\x02\x03'), (0xFE00, b'CAMDEF_SIM_01234'), (0x10000, b'CAMADJ_SIM_56789'), (0x10200, b'FIRM_MAIN_SIM_00')):
            self.nand_sectors[lba] = (tag + bytes(512 - len(tag)))
        def nand_ptbl_op(m):
            if m.r[0] == 0: m.write_bytes(m.r[3], bytes(self.nand_ptbl[:0x400])); return 0
            return 0
        def nand_rawrd(m):
            sec, buf = m.r[0], m.r[1]
            if self.nand_fail:
                r = self.nand_fail('raw', sec, 1)
                if r: return r
            o = sec * 512
            m.write_bytes(buf, bytes(self.nand_ipl[o:o + 512]).ljust(512, b'\xff'))
            return 0
        def nand_rd(m):
            lba, n, buf = m.r[0], m.r[1], m.r[2]
            if self.nand_fail:
                r = self.nand_fail('rd', lba, n)
                if r: return r
            out = bytearray()
            ff = b'\xff' * 512
            for k in range(n):
                out.extend(self.nand_sectors.get(lba + k, ff))
            m.write_bytes(buf, bytes(out))
            return 0
        for a, f in ((0x26C8C, job), (0x191BF0, lambda m: self.now), (0x40A28, lambda m: self.slot), (0x14E780, lambda m: self.card), (0x20D30, lambda m: self.net), (0x163A54, lambda m: 0), (0xA1ADC, lambda m: 0),
                     (0xF06D0, fopen), (0x31535C, fwrite), (0x3155B8, fseek), (0x1ACAC, fread), (0x290D0, whole), (0x1AC74, lambda m: len(self.files[self.cur])), (0x1AC3C, fclose), (0xA8D08, lambda m: self.store.append('item %x' % m.r[1]) or 0),
                     (0x2F8A0, lambda m: self.store.append('COMMIT') or 0), (0x109F50, lambda m: self.clock), (0x215EF0, packet),
                     (0xAA7C, lambda m: 0), (0x2342FC, lambda m: 0), (0x234304, lambda m: 0), (0x2338EC, lambda m: 0), (0x234154, lambda m: 0), (0x195670, lambda m: 0), (0x1957EC, lambda m: 0),
                     (0x9C00, nand_ptbl_op), (0x9F34, nand_rawrd), (0xAEB4, nand_rd)): e.hooks[a] = r0(f)
        def gp(m):
            if m.r[0] in self.props: m.r[0] = self.props[m.r[0]]; return True
        e.hooks[0x15728C] = gp
        # Initialize the firmware's own NAND partition table parser (0x2358D0 -> 0xC1574840 / 0xC157474C)
        e.call(0x2358D0)
        # as the photo screen is in use: ready, card, pictures left; live picture 720 x 480 shown 640 x 480
        for a, v in ((0xC09B7EE4, 1), (0xC14010D0, 1), (0xC14010E4, 60000000), (0xC1424AFC, 500), (0xC1411084, 0x46464F4C), (0xC141108C, 0), (0xC1411088, 0), (0xC14098A0, 0)): e.w32(a, v)
        e.w8(0xC150B2D8, 5); e.w8(FORMAT, 0); self.aspect(0)
        for a, v in (words or {}).items(): e.w32(a, v)
        if not module: self.log.clear(); self.store.clear(); self.jobs.clear(); return
        e.call(S['begin']); e.dcache.clear(); self.log.clear(); self.store.clear(); self.jobs.clear()
        bad = [hex(p[0]) for p in self.o.patches if e.r32(p[0]) == p[1]]; assert not bad, ('not installed', bad)
    def evd(self, i, value):
        """event with a value behind a pointer, as the internal events and the timer have it"""
        e = self.e; m, q, d = e.alloc(0x40), e.alloc(0x20), e.alloc(0x40); self.log.clear(); e.w32(d, value); e.w32(q, i); e.w32(q + 4, d); e.w32(m, 0); e.w32(m + 4, 0); e.w32(m + 8, i); e.w32(m + 12, q)
        e.call(0x1499CC, CTX, m); self.run(); return list(self.log)
    def aspect(self, n):
        e = self.e; e.w8(ASPECT, n); x, y, w, h, X, Y, W, H = {0: (0, 0, 720, 480, 40, 0, 640, 480), 1: (0, 27, 720, 426, 0, 0, 720, 480), 2: (0, 60, 720, 360, 0, 37, 720, 405), 3: (90, 0, 540, 480, 120, 0, 480, 480)}[n]
        for o, v in ((0x68, w), (0x6A, h), (0x6C, x), (0x6E, y), (0x7A, W), (0x7C, H), (0x7E, X), (0x80, Y)): e.w16(COPY + o, v)
        e.w8(COPY + 0x83, 0); self.view = (x, y, w, h, X, Y, W, H)
    def live_start(self):
        """the official program sets up the picture plane anew: the packet passes 37788"""
        e = self.e; p = e.alloc(0xA0); e.write_bytes(p, e.read_bytes(COPY, 0xA0)); e.call(0x37788, p)
    quick = False                                        # True: one tap at once after the other
    def later(self): self.now += 0 if self.quick else 600
    def tap(self, x, y): self.later(); return super().tap(x, y)
    def double(self, x, y): self.later(); return super().double(x, y)
    def swipe(self, *a): self.later(); return super().swipe(*a)
    def tick(self, ms=100, n=1):
        for _ in range(n): self.now += ms; self.log.clear(); self.e.call(self.S['gui_tick']); self.run()
        return list(self.log)
    def work(self, limit=2000):
        """worker task: our own jobs"""
        r = []
        while self.jobs and len(r) < limit:
            f, d = self.jobs.pop(0)
            n = [k for k, v in self.S.items() if v == f and k[0] != '$']
            if n: a = self.e.alloc(len(d) + 4); self.e.write_bytes(a, d); self.e.call(f, a); r.append(n[0])
            else: r.append('%x' % f)
        return r
    def rw(self): r = self.e.r32(ROLL); return dict(magic=chr(r >> 24) if r >> 24 else '', size=r >> 16 & 255, taken=r >> 8 & 255, film=r >> 6 & 3, up=r >> 4 & 1, finder=r >> 3 & 1, date=r >> 2 & 1, state=['OFF', 'READY', 'EXPOSED', 'FULL'][r & 3])
    def expose(self): self.e.call(self.S['roll_exposed'])
    def closed(self, n, ok=1, folder=b'604YICAM', kind=b'JPG'):
        e = self.e; e.write_bytes(0xC14038D4, folder); e.write_bytes(0xC14093F0, b'P%07d' % n + kind); e.call(self.S['roll_closed'], ok, int(kind == b'JPG'))
