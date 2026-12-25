#!/usr/bin/env python3
"""Synthetic SD card for the file system emulation: MBR + one exFAT or FAT32
volume with a DCIM tree like a used card.  Sparse, read-only pattern data
for file contents.  Every sector range knows what it belongs to."""
import struct, bisect, random

SEC = 512

def u16(v): return struct.pack('<H', v)
def u32(v): return struct.pack('<I', v)
def u64(v): return struct.pack('<Q', v)

def csum32(data, skip=()):
    s = 0
    for i, b in enumerate(data):
        if i in skip: continue
        s = (((s & 1) << 31) | (s >> 1)) + b & 0xFFFFFFFF
    return s

def upcase_table():
    """compressed up-case table (runs of identity mappings are FFFF,count)"""
    m = []
    for c in range(0x10000):
        u = c
        if c < 0xD800 or c > 0xDFFF:
            s = chr(c).upper()
            if len(s) == 1 and ord(s) < 0x10000: u = ord(s)
        m.append(u)
    out = []
    i = 0
    while i < 0x10000:
        if m[i] == i:
            j = i
            while j < 0x10000 and m[j] == j: j += 1
            if j - i > 2:
                out += [0xFFFF, j - i]; i = j; continue
        out.append(m[i]); i += 1
    return b''.join(u16(x) for x in out), m

class Disk:
    def __init__(self, total):
        self.total = total
        self.sec = {}
        self.regions = []        # (start, end, name)
    def put(self, lba, data):
        for i in range(0, len(data), SEC):
            d = bytes(data[i:i+SEC]); d += bytes(SEC-len(d))
            self.sec[lba + i//SEC] = d
    def read(self, lba, n):
        return b''.join(self.sec.get(lba+i, bytes(SEC)) for i in range(n))
    def write(self, lba, data):
        self.put(lba, data)
    def region(self, s, e, name):
        self.regions.append((s, e, name)); self.regions.sort()
        self._k = [r[0] for r in self.regions]
    def what(self, lba):
        i = bisect.bisect_right(self._k, lba) - 1
        if i >= 0 and self.regions[i][0] <= lba < self.regions[i][1]:
            return self.regions[i][2], lba - self.regions[i][0]
        return '?', lba

class ExFat:
    """clusters are handed out in order; fragment=True splits a file"""
    def __init__(self, total=124735488, start=32768, spc_shift=8, fat_off=16384, heap_off=32768):
        self.d = d = Disk(total)
        self.start = start; self.spcs = spc_shift; self.spc = 1 << spc_shift
        self.fat_off = fat_off; self.heap = heap_off
        self.vol = total - start
        self.ncl = (self.vol - heap_off) // self.spc
        self.fat_len = heap_off - fat_off
        self.fat = {0: 0xFFFFFFF8, 1: 0xFFFFFFFF}
        self.next = 2
        self.used = set()
        d.region(0, 1, 'MBR')
        d.region(start, start + 24, 'VBR')
        d.region(start + fat_off, start + fat_off + self.fat_len, 'FAT')
        mbr = bytearray(512)
        mbr[0x1BE:0x1CE] = bytes([0, 0x82, 3, 0, 7, 0xFE, 0xFF, 0xFF]) + u32(start) + u32(self.vol)
        mbr[510:512] = b'\x55\xAA'
        d.put(0, mbr)
        # bitmap
        bl = (self.ncl + 7) // 8
        self.bm_cl = self.alloc(bl, 'bitmap'); self.bm_len = bl
        t, self.um = upcase_table()
        self.up_cl = self.alloc(len(t), 'upcase'); self.up = t
        d.put(self.c2l(self.up_cl[0]), t)
        self.root = self.newdir('ROOT')
        self.root['ents'] = [bytes([0x83, 4]) + 'CARD'.encode('utf-16le') + bytes(22),
                             bytes([0x81, 0]) + bytes(18) + u32(self.bm_cl[0]) + u64(bl),
                             bytes([0x82, 0, 0, 0]) + u32(csum32(t)) + bytes(12) + u32(self.up_cl[0]) + u64(len(t))]
    def c2l(self, c): return self.start + self.heap + (c - 2) * self.spc
    def alloc(self, nbytes, name, frag=0, chain=True):
        n = max(1, (nbytes + self.spc * SEC - 1) // (self.spc * SEC))
        cl = []
        for i in range(n):
            if frag and i and i % frag == 0: self.next += 1
            cl.append(self.next); self.used.add(self.next); self.next += 1
        if chain:
            for a, b in zip(cl, cl[1:]): self.fat[a] = b
            self.fat[cl[-1]] = 0xFFFFFFFF
        run = 0
        for i in range(1, n + 1):
            if i == n or cl[i] != cl[i-1] + 1:
                self.d.region(self.c2l(cl[run]), self.c2l(cl[i-1]) + self.spc, name + ('' if run == 0 else '+%d' % run)); run = i
        return cl
    def newdir(self, name, clusters=1):
        cl = self.alloc(clusters * self.spc * SEC, 'dir:' + name)
        return {'name': name, 'cl': cl, 'ents': [], 'len': len(cl) * self.spc * SEC}
    def entry(self, name, attr, first, size, nofat, stamp=0x4D1A6000):
        n16 = [ord(c) for c in name]
        h = 0
        for c in n16:
            for b in u16(self.um[c]): h = ((h << 15 | h >> 1) & 0xFFFF) + b & 0xFFFF
        ne = (len(n16) + 14) // 15
        e = bytearray(bytes([0x85, 1 + ne, 0, 0]) + u16(attr) + u16(0) + u32(stamp) * 3 + bytes(12))
        e += bytes([0xC0, 3 if nofat else 1, 0, len(n16)]) + u16(h) + u16(0) + u64(size) + u32(0) + u32(first) + u64(size)
        for i in range(ne):
            p = n16[15*i:15*i+15]; p += [0] * (15 - len(p))
            e += bytes([0xC1, 0]) + b''.join(u16(x) for x in p)
        s = 0
        for i, b in enumerate(e):
            if i in (2, 3): continue
            s = ((s << 15 | s >> 1) & 0xFFFF) + b & 0xFFFF
        e[2:4] = u16(s)
        return bytes(e)
    def mkdir(self, parent, name, clusters=1, nofat=False):
        dd = self.newdir(name, clusters)
        parent['ents'].append(self.entry(name, 0x10, dd['cl'][0], dd['len'], nofat))
        return dd
    def addfile(self, parent, name, size, frag=0, nofat=False, attr=0x20, stamp=0x4D1A6000):
        cl = self.alloc(size, parent['name'] + '/' + name, frag, chain=not nofat) if size else [0]
        parent['ents'].append(self.entry(name, attr, cl[0], size, nofat, stamp))
        return cl
    def flush(self, dirs):
        d = self.d
        for dd in dirs:
            b = b''.join(dd['ents'])
            assert len(b) <= dd['len'], (dd['name'], len(b))
            for i, c in enumerate(dd['cl']):
                p = b[i*self.spc*SEC:(i+1)*self.spc*SEC]
                if p: d.put(self.c2l(c), p)
        s = {}
        for c, v in self.fat.items():
            s.setdefault(c // 128, bytearray(512))[4*(c % 128):4*(c % 128)+4] = u32(v)
        for k, v in s.items(): d.put(self.start + self.fat_off + k, bytes(v))
        bm = bytearray(self.bm_len)
        for c in self.used: bm[(c-2) >> 3] |= 1 << ((c-2) & 7)
        last = max(self.used)
        d.put(self.c2l(self.bm_cl[0]), bytes(bm[:(last >> 3) + 512]))
        v = bytearray(512)
        v[0:11] = b'\xEB\x76\x90EXFAT   '
        v[64:72] = u64(self.start); v[72:80] = u64(self.vol)
        v[80:84] = u32(self.fat_off); v[84:88] = u32(self.fat_len)
        v[88:92] = u32(self.heap); v[92:96] = u32(self.ncl); v[96:100] = u32(self.root['cl'][0])
        v[100:104] = u32(0x12345678); v[104:106] = u16(0x100); v[108] = 9; v[109] = self.spcs
        v[110] = 1; v[111] = 0x80; v[112] = 0
        v[510:512] = b'\x55\xAA'
        ext = bytearray(512); ext[510:512] = b'\x55\xAA'
        r = bytes(v) + bytes(ext) * 8 + bytes(512) * 2
        c = csum32(r, (106, 107, 112))
        r += u32(c) * 128
        d.put(self.start, r); d.put(self.start + 12, r)

class Fat32:
    def __init__(self, total=62333952, start=8192, spc_shift=6, rsv=32):
        self.d = d = Disk(total)
        self.start = start; self.spcs = spc_shift; self.spc = 1 << spc_shift; self.vol = total - start
        fl = 1
        while True:
            ncl = (self.vol - rsv - 2 * fl) // self.spc
            need = ((ncl + 2) * 4 + 511) // 512
            if need <= fl: break
            fl = need
        self.fl = fl; self.ncl = ncl; self.rsv = rsv
        self.heap = rsv + 2 * fl
        self.fat = {0: 0x0FFFFFF8, 1: 0x0FFFFFFF}; self.next = 2; self.used = set()
        d.region(0, 1, 'MBR'); d.region(start, start + rsv, 'VBR')
        d.region(start + rsv, start + rsv + fl, 'FAT'); d.region(start + rsv + fl, start + rsv + 2 * fl, 'FAT2')
        mbr = bytearray(512)
        mbr[0x1BE:0x1CE] = bytes([0, 0x82, 3, 0, 0xC, 0xFE, 0xFF, 0xFF]) + u32(start) + u32(self.vol)
        mbr[510:512] = b'\x55\xAA'; d.put(0, mbr)
        self.root = self.newdir('ROOT')
    def c2l(self, c): return self.start + self.heap + (c - 2) * self.spc
    def alloc(self, nbytes, name, frag=0, chain=True):
        n = max(1, (nbytes + self.spc * SEC - 1) // (self.spc * SEC)); cl = []
        for i in range(n):
            if frag and i and i % frag == 0: self.next += 1
            cl.append(self.next); self.used.add(self.next); self.next += 1
        for a, b in zip(cl, cl[1:]): self.fat[a] = b
        self.fat[cl[-1]] = 0x0FFFFFFF
        run = 0
        for i in range(1, n + 1):
            if i == n or cl[i] != cl[i-1] + 1:
                self.d.region(self.c2l(cl[run]), self.c2l(cl[i-1]) + self.spc, name + ('' if run == 0 else '+%d' % run)); run = i
        return cl
    def newdir(self, name, clusters=1):
        cl = self.alloc(clusters * self.spc * SEC, 'dir:' + name)
        return {'name': name, 'cl': cl, 'ents': [], 'len': len(cl) * self.spc * SEC}
    def entry(self, name, attr, first, size):
        n, _, x = name.partition('.')
        return n.ljust(8).encode() + x.ljust(3).encode() + bytes([attr]) + bytes(8) + u16(first >> 16) + bytes(4) + u16(first & 0xFFFF) + u32(size)
    def mkdir(self, parent, name, clusters=1, nofat=False):
        dd = self.newdir(name, clusters)
        parent['ents'].append(self.entry(name, 0x10, dd['cl'][0], 0))
        dd['ents'] += [b'.'.ljust(11) + bytes([0x10]) + self.entry('A', 0, dd['cl'][0], 0)[12:],
                       b'..'.ljust(11) + bytes([0x10]) + self.entry('A', 0, 0 if parent is self.root else parent['cl'][0], 0)[12:]]
        return dd
    def addfile(self, parent, name, size, frag=0, nofat=False, attr=0x20, stamp=0):
        cl = self.alloc(size, parent['name'] + '/' + name, frag)
        parent['ents'].append(self.entry(name, attr, cl[0], size)); return cl
    def flush(self, dirs):
        d = self.d
        for dd in dirs:
            b = b''.join(dd['ents']); assert len(b) <= dd['len'], (dd['name'], len(b))
            for i, c in enumerate(dd['cl']):
                p = b[i*self.spc*SEC:(i+1)*self.spc*SEC]
                if p: d.put(self.c2l(c), p)
        s = {}
        for c, v in self.fat.items():
            s.setdefault(c // 128, bytearray(512))[4*(c % 128):4*(c % 128)+4] = u32(v)
        for k, v in s.items():
            d.put(self.start + self.rsv + k, bytes(v)); d.put(self.start + self.rsv + self.fl + k, bytes(v))
        v = bytearray(512)
        v[0:11] = b'\xEB\x58\x90MSDOS5.0'
        v[11:13] = u16(512); v[13] = self.spc; v[14:16] = u16(self.rsv); v[16] = 2; v[21] = 0xF8
        v[24:26] = u16(63); v[26:28] = u16(255); v[28:32] = u32(self.start); v[32:36] = u32(self.vol)
        v[36:40] = u32(self.fl); v[44:48] = u32(self.root['cl'][0]); v[48:50] = u16(1); v[50:52] = u16(6)
        v[64] = 0x80; v[66] = 0x29; v[67:71] = u32(0x12345678); v[71:82] = b'NO NAME    '; v[82:90] = b'FAT32   '
        v[510:512] = b'\x55\xAA'
        fi = bytearray(512); fi[0:4] = b'RRaA'; fi[484:488] = b'rrAa'; fi[488:492] = u32(self.ncl - len(self.used)); fi[492:496] = u32(self.next); fi[510:512] = b'\x55\xAA'
        d.put(self.start, v); d.put(self.start + 1, fi); d.put(self.start + 6, v); d.put(self.start + 7, fi)

def example_card(kind='exfat', nofat=False, frag603=0, small=False, sizes=None):
    """DCIM tree like a used card. Returns (fs, dict of dirs, file list)"""
    rnd = random.Random(5)
    fs = ExFat() if kind == 'exfat' else Fat32()
    k = 1 if kind == 'exfat' else 3
    dcim = fs.mkdir(fs.root, 'DCIM', nofat=nofat)
    dirs = {'DCIM': dcim}; files = []
    plan = [('100CAM_A', [('_MG_%04d.JPG' % i, 4000000 + rnd.randrange(3000000)) for i in range(1, 25)]),
            ('101CAM_A', [('IMG_%04d.JPG' % i, 4000000 + rnd.randrange(6000000)) for i in range(1, 982)]),
            ('602CAM_B', None),
            ('603YICAM', [('YDXJ%04d.JPG' % i, 5000000 + rnd.randrange(6000000)) for i in range(1, 311)])]
    other = []
    for i in range(1, 1015 - 36 + 1):
        other.append(('DSCF%04d.JPG' % i, 9000000 + rnd.randrange(5000000)))
        if i <= 167: other.append(('._DSCF%04d.JPG' % i if kind == 'exfat' else 'X_%05d.JPG' % i, 4096))
    for i in range(1000, 1035): other.append(('DSCF%04d.NEF' % i, 60000000))
    other.append(('DSCF2000.RW2', 50000000))
    if small:
        plan = [(n, (f or other)[:40]) for n, f in plan]
    for n, f in plan:
        f = f or other
        need = (len(f) * 96 + 64) // (fs.spc * SEC) + 1
        dd = dirs[n] = fs.mkdir(dcim, n, clusters=need, nofat=nofat)
        for name, sz in f:
            cl = fs.addfile(dd, name, sz, frag=frag603 if n == '603YICAM' else 0, nofat=nofat)
            files.append((n, name, sz, cl))
    for n in ('EXTRA_A', 'EXTRA__B'): dirs[n] = fs.mkdir(dcim, n, nofat=nofat)
    fs.flush([fs.root] + list(dirs.values()))
    return fs, dirs, files

if __name__ == '__main__':
    fs, dirs, files = example_card()
    print('clusters', fs.ncl, 'used', len(fs.used), 'files', len(files), 'sectors kept', len(fs.d.sec))
    for r in fs.d.regions[:12]: print(r)
