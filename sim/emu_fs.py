#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Runs the firmware's own 'open picture and read its header' code on a synthetic file.

File system calls are replaced by Python (nothing of the card code runs):
  314FF4 read  3155B8 seek  3155DC tell  3155E8 size  F011C open  F0190 close  315E8C directory re-read
Every call is recorded in FS.log."""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from armemu import Emu, EmuError  # noqa: E402

FILEINFO = 0xC1403E38
UICTX = 0xC1401074
M32 = 0xFFFFFFFF


class FS:
    def __init__(self, e, data, name=b"IMG_0001JPG"):
        self.e, self.data, self.pos, self.log = e, data, 0, []
        self.errors = []
        self.calls = {}
        h = e.hooks
        h[0x314FF4] = self.read
        h[0x3155B8] = self.seek
        h[0x3155DC] = self.tell
        h[0x3155E8] = self.size
        h[0xF011C] = self.open
        h[0xF0190] = self.close
        h[0x315E8C] = self.dirlist
        h[0x198ECC] = self.nop("wait_sem")
        h[0x198D44] = self.nop("signal_sem")
        h[0x1F2C8] = self.err
        # work memory the firmware expects
        e.w32(UICTX + 0x5C, 1)                       # card ready
        e.w32(0xC1409408, 1)                         # number of pictures
        e.w32(0xC1421D60, 0xC1700000)                # DCIM directory handle block
        e.w32(0xC1700000, 7)
        order = 0xC1700100
        e.w32(order, 0)
        e.w32(0xC09B0498, order)
        e.write_bytes(0x42B7F400, name + b"\x20" + struct.pack("<HH", 0, 0) + b"\0" * 4)
        e.write_bytes(0xC14093D0, name + b"\x20" + b"\0" * 8)

    def nop(self, n):
        def f(e):
            self.calls[n] = self.calls.get(n, 0) + 1
            e.r[0] = 0
            return True
        return f

    def err(self, e):
        self.errors.append((e.r[0], e.r[14]))
        return True

    def read(self, e):
        r = e.r
        n = r[2]
        d = self.data[self.pos:self.pos + n]
        e.write_bytes(r[1], d)
        self.log.append(("read", self.pos, n, len(d), r[14], r[1]))
        self.pos += len(d)
        if r[3]: e.w32(r[3], 0 if len(d) == n else 0x10)
        e.w32(r[0] + 0xC, len(d))
        e.w32(r[0] + 4, self.pos); e.w32(r[0] + 8, 0)
        r[0] = 0
        return True

    def seek(self, e):
        r = e.r
        off = e.r32(r[0] + 4)
        if off & 0x80000000: off -= 1 << 32
        new = off if r[1] == 0 else self.pos + off
        self.log.append(("seek", self.pos, new, r[1], r[14], 0))
        self.pos = new
        if r[2]: e.w32(r[2], 0)
        e.w32(r[0] + 4, new & M32); e.w32(r[0] + 8, 0)
        r[0] = 0
        return True

    def tell(self, e):
        r = e.r
        e.w32(r[0] + 4, self.pos); e.w32(r[0] + 8, 0)
        if r[1]: e.w32(r[1], 0)
        r[0] = 0
        return True

    def size(self, e):
        r = e.r
        e.w32(r[1], len(self.data)); e.w32(r[1] + 4, 0)
        if r[2]: e.w32(r[2], 0)
        self.log.append(("size", self.pos, len(self.data), 0, r[14], 0))
        r[0] = 0
        return True

    def open(self, e):
        self.log.append(("open", 0, e.r[1], 0, e.r[14], 0))
        self.pos = 0
        e.w32(0xC1409884, 5)
        e.r[0] = 0
        return True

    def close(self, e):
        self.log.append(("close", 0, 0, 0, e.r[14], 0))
        e.w32(0xC1409884, M32)
        e.r[0] = 0
        return True

    def dirlist(self, e):
        self.log.append(("dirlist", 0, 0, 0, e.r[14], 0))
        p = e.r32(e.r[13])
        if p: e.w32(p, 0)
        e.r[0] = 0
        return True

    def summary(self, title=""):
        print("==", title)
        rd = [x for x in self.log if x[0] == "read"]
        tot = 0
        i = 0
        out = []
        for x in self.log:
            if x[0] == "read":
                tot += x[3]
                if out and out[-1][0] == "read" and out[-1][1] + out[-1][2] == x[1] and out[-1][3] == x[2]:
                    out[-1][2] += x[3]; out[-1][4] += 1
                else:
                    out.append(["read", x[1], x[3], x[2], 1, x[4]])
            else:
                out.append([x[0], x[1], x[2], x[3], 1, x[4]])
        for o in out:
            if o[0] == "read":
                print("  read  at %#9x  %7d bytes in %4d calls of %d   (from %x)" % (o[1], o[2], o[4], o[3], o[5]))
            elif o[0] == "seek":
                print("  seek  %#x -> %#x whence %d (from %x)" % (o[1], o[2], o[3], o[5]))
            else:
                print("  %-7s %s (from %x)" % (o[0], o[2], o[5]))
        print("  total: %d reads, %d bytes, errors %s" % (len(rd), tot, [(hex(a), hex(b)) for a, b in self.errors]))


def fileinfo(e):
    p = FILEINFO
    f = dict(previewW=e.r16(p + 0x5C), previewH=e.r16(p + 0x5E), fullH=e.r16(p + 0x6A), fullW=e.r16(p + 0x6C),
             x14=e.r32(p + 0x14), x18=e.r32(p + 0x18), x54=e.r32(p + 0x54), x58=e.r32(p + 0x58), samp=e.r8(p + 0x41),
             x44=e.r8(p + 0x44), x66=e.r16(p + 0x66))
    return {k: hex(v) for k, v in f.items()}


def run_header(path, mode=0x24, trace=False, maxi=20_000_000, name=b"IMG_0001JPG"):
    e = Emu()
    fs = FS(e, open(path, "rb").read(), name)
    e.max_insn = maxi
    if trace: e.calls = []
    try:
        r = e.call(0x30408, mode, 0, 1)
    except EmuError as x:
        print("EMU ERROR", x, "lr", hex(e.r[14]))
        r = None
    return e, fs, r


if __name__ == "__main__":
    for f in sys.argv[1:]:
        e, fs, r = run_header(f)
        fs.summary(f)
        print("  result", r, "insns", e.icount)
        print("  fileinfo", fileinfo(e))
        print("  C1409428.. %s" % [hex(e.r32(0xC1409428 + i)) for i in (0x30, 0x200, 0x204, 0x208)], "PV hdr struct C1422214:",
              [hex(e.r32(0xC142224C + i)) for i in range(0, 0x80, 4)])
