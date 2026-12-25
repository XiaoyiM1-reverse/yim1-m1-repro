#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent look at an exFAT card image (only the sectors, nothing of the firmware and nothing of vdisk's book-keeping):
partition table, boot sector, FAT, allocation bitmap, directories with their check sums, file contents."""
import struct


class ExFatReader:
    def __init__(self, disk):
        self.d = disk
        mbr = disk.read(0, 1)
        self.vol = struct.unpack_from("<I", mbr, 0x1BE + 8)[0]
        b = disk.read(self.vol, 1)
        assert b[3:11] == b"EXFAT   ", b[:16]
        self.fat, self.fatlen, self.heap, self.ncl, self.root = struct.unpack_from("<5I", b, 80)
        self.spc = 1 << b[109]
        self.bytes_per_cl = self.spc << 9
        self._fat = {}
        self.bitmap = None
        self.owner = {}
        self.problems = []

    def next(self, c):
        s = c // 128
        if s not in self._fat:
            self._fat[s] = struct.unpack("<128I", self.d.read(self.vol + self.fat + s, 1))
        return self._fat[s][c % 128]

    def chain(self, first, size, contiguous, name):
        n = (size + self.bytes_per_cl - 1) // self.bytes_per_cl
        out, c = [], first
        for i in range(n):
            if not 2 <= c < self.ncl + 2:
                self.problems.append("%s: cluster %#x outside the card" % (name, c))
                break
            out.append(c)
            c = c + 1 if contiguous else self.next(c)
        else:
            if not contiguous and n and c != 0xFFFFFFFF:
                self.problems.append("%s: chain goes on behind the end (%#x)" % (name, c))
        for c in out:
            if c in self.owner:
                self.problems.append("%s: cluster %d also belongs to %s" % (name, c, self.owner[c]))
            self.owner[c] = name
        return out

    def bitmap_at(self):
        """(first sector, number of sectors) of the allocation bitmap"""
        if self.bitmap is None:
            self.tree()
        return self._bm

    def data(self, cl, size):
        out, i = [], 0
        while i < len(cl):                                                    # neighbours in one go
            j = i
            while j + 1 < len(cl) and cl[j + 1] == cl[j] + 1:
                j += 1
            out.append(self.d.read(self.vol + self.heap + (cl[i] - 2) * self.spc, (j - i + 1) * self.spc))
            i = j + 1
        return b"".join(out)[:size]

    def rootdir(self):
        cl, c = [], self.root
        while 2 <= c < self.ncl + 2:
            cl.append(c)
            c = self.next(c)
        for c in cl:
            self.owner[c] = "/"
        return self.data(cl, len(cl) * self.bytes_per_cl)

    def entries(self, raw, where):
        i = 0
        while i + 32 <= len(raw):
            t = raw[i]
            if t == 0:
                break
            if t == 0x81 and self.bitmap is None:
                first, size = struct.unpack_from("<IQ", raw, i + 20)
                self.bitmap = self.data(self.chain(first, size, False, "bitmap"), size)
                self._bm = (self.vol + self.heap + (first - 2) * self.spc, (size + 511) // 512)
            if t == 0x82:
                first, size = struct.unpack_from("<IQ", raw, i + 20)
                self.chain(first, size, False, "upcase")
            if t == 0x85:
                n = raw[i + 1]
                e = raw[i:i + 32 * (n + 1)]
                s = 0
                for k, b in enumerate(e):
                    if k not in (2, 3):
                        s = ((s << 15 | s >> 1) & 0xFFFF) + b & 0xFFFF
                st = e[32:64]
                name = b"".join(e[64 + 32 * k + 2:64 + 32 * k + 32] for k in range(n - 1)).decode("utf-16le")[:st[3]]
                valid, first, size = struct.unpack_from("<Q", st, 8)[0], struct.unpack_from("<I", st, 20)[0], struct.unpack_from("<Q", st, 24)[0]
                if s != struct.unpack_from("<H", e, 2)[0] or st[0] != 0xC0:
                    self.problems.append("%s/%s: bad check sum of the directory entry" % (where, name))
                yield {"name": name, "dir": bool(e[4] & 0x10), "size": size, "valid": valid, "first": first, "contiguous": bool(st[1] & 2), "path": where + "/" + name}
                i += 32 * (n + 1)
            else:
                i += 32

    def tree(self):
        """{path: entry with its clusters} of all files, everything checked against the bitmap"""
        files = {}
        todo = [("", self.rootdir())]
        while todo:
            where, raw = todo.pop()
            for f in self.entries(raw, where):
                f["cl"] = self.chain(f["first"], f["size"], f["contiguous"], f["path"]) if f["size"] else []
                if f["dir"]:
                    todo.append((f["path"], self.data(f["cl"], f["size"])))
                else:
                    if f["valid"] != f["size"]:
                        self.problems.append("%s: valid length %d of %d" % (f["path"], f["valid"], f["size"]))
                    files[f["path"]] = f
        if self.bitmap:
            for c, who in self.owner.items():
                if not self.bitmap[(c - 2) >> 3] >> ((c - 2) & 7) & 1:
                    self.problems.append("%s: cluster %d is not marked as used" % (who, c))
        return files

    def read(self, f):
        return self.data(f["cl"], f["size"])


class Fat32Reader:
    """the same for FAT32: both FATs, directories with long names, file contents"""

    def __init__(self, disk):
        self.d = disk
        mbr = disk.read(0, 1)
        self.vol = struct.unpack_from("<I", mbr, 0x1BE + 8)[0]
        b = disk.read(self.vol, 1)
        assert b[82:87] == b"FAT32", b[:96]
        self.spc = b[13]
        rsv, nf = struct.unpack_from("<H", b, 14)[0], b[16]
        self.fatlen, self.root = struct.unpack_from("<I", b, 36)[0], struct.unpack_from("<I", b, 44)[0]
        self.fat = self.vol + rsv
        self.nf = nf
        self.heap = self.fat + nf * self.fatlen
        self.bytes_per_cl = self.spc << 9
        self._fat, self.owner, self.problems = {}, {}, []

    def next(self, c):
        s = c // 128
        if s not in self._fat:
            a = self.d.read(self.fat + s, 1)
            if self.nf > 1 and self.d.read(self.fat + self.fatlen + s, 1) != a:
                self.problems.append("the two FATs differ in sector %d" % s)
            self._fat[s] = struct.unpack("<128I", a)
        return self._fat[s][c % 128] & 0x0FFFFFFF

    def chain(self, first, name):
        out, c = [], first
        while 2 <= c < 0x0FFFFFF0:
            if c in self.owner:
                self.problems.append("%s: cluster %d also belongs to %s" % (name, c, self.owner[c]))
                break
            self.owner[c] = name
            out.append(c)
            c = self.next(c)
        if c < 0x0FFFFFF8:
            self.problems.append("%s: chain ends with %#x" % (name, c))
        return out

    def data(self, cl, size):
        return b"".join(self.d.read(self.heap + (c - 2) * self.spc, self.spc) for c in cl)[:size]

    def tree(self):
        files, todo = {}, [("", self.root)]
        while todo:
            where, first = todo.pop()
            cl = self.chain(first, where or "/")
            raw = self.data(cl, len(cl) * self.bytes_per_cl)
            for i in range(0, len(raw), 32):
                e = raw[i:i + 32]
                if not e[0]:
                    break
                if e[0] in (0xE5, 0x2E) or e[11] & 8:
                    continue
                name = e[:8].decode("latin1").rstrip() + ("." + e[8:11].decode("latin1").rstrip() if e[8:11].strip() else "")
                c = struct.unpack_from("<H", e, 20)[0] << 16 | struct.unpack_from("<H", e, 26)[0]
                size = struct.unpack_from("<I", e, 28)[0]
                p = where + "/" + name
                if e[11] & 0x10:
                    todo.append((p, c))
                else:
                    k = self.chain(c, p) if size else []
                    if len(k) != (size + self.bytes_per_cl - 1) // self.bytes_per_cl:
                        self.problems.append("%s: %d clusters for %d bytes" % (p, len(k), size))
                    files[p] = {"path": p, "size": size, "cl": k}
        return files

    def read(self, f):
        return self.data(f["cl"], f["size"])


def index(data):
    """our index block at the end of a photo file -> None or dictionary, every rule of live.c checked"""
    if len(data) < 2048 or data[-2:] != b"\xff\xd9":
        return None
    x = struct.unpack("<256I", data[-1024:])
    if x[0] != 0x564C314D or x[254] != 0x564C314D:
        return None
    d = {"version": x[1], "n": x[2], "w": x[3], "h": x[4], "photo": x[5], "clip": x[6], "raw": x[200:203], "behind": x[253],
         "polls": x[160], "fresh": x[161], "good": x[162], "bad": x[163], "msum": x[164], "mmax": x[165], "lag": x[170], "waits": x[171],
         "q": x[172], "count": x[173], "since": x[174], "problems": [], "pics": []}
    p = d["problems"]
    if d["photo"] + d["behind"] != len(data):
        p.append("photo %d + behind %d is not the file length %d" % (d["photo"], d["behind"], len(data)))
    base = d["photo"]
    last = None
    for k in range(d["n"]):
        off, size, ago = x[8 + 3 * k:11 + 3 * k]
        j = data[base + off:base + off + size]
        if (base + off) % 512:
            p.append("picture %d not at the start of a sector" % k)
        if j[:2] != b"\xff\xd8" or j[-2:] != b"\xff\xd9":
            p.append("picture %d is no JPEG (%s .. %s)" % (k, j[:2].hex(), j[-2:].hex()))
        if last is not None and not 0 < last - ago < 400:
            p.append("picture %d: time %d after %d" % (k, ago, last))
        last = ago
        d["pics"].append((off, size, ago, j))
    return d


if __name__ == "__main__":
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import vdisk
    fs, dirs, files = vdisk.example_card("exfat", small=True)
    r = ExFatReader(fs.d)
    t = r.tree()
    print(len(t), "files,", len(files), "expected,", len(r.owner), "clusters, problems", r.problems[:5])
