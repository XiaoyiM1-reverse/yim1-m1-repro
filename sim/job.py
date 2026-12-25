#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""job.py FILE [JOB]  runs a complete playback job of the worker task in the emulator:
   79764 = still picture for the normal view   {callback, index, type 0, flag 2}
   7B7D0 = same for RAW/DNG       7A150 = still picture inside a rectangle      7B2DC = zoom start
Hardware is not modelled. The JPEG decoder request (2D08AC) and the scaler (2C9BD4) are recorded, not run
(both return success).  Prints files opened, bytes read, decode size, scaler calls, result given to the GUI."""
import os, struct, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from emu_fs import FS, fileinfo, FILEINFO
from armemu import Emu, EmuError


class Job:
    def __init__(self, path, patch=None, name=b"IMG_0001JPG"):
        e = self.e = Emu(); e.max_insn = 60_000_000
        self.data = open(path, "rb").read()
        self.fs = FS(e, self.data, name)
        self.dec, self.scale, self.msg, self.delay, self.shown = [], [], [], [], []
        h = e.hooks
        def op(e):                                  # 3148D0(.., name, handle*, mode, err*)
            fs = self.fs
            fs.log.append(("open", 0, e.r[1], 0, e.r[14], 0)); fs.pos = 0
            e.w32(e.r32(e.r[13]), 0); e.w32(e.r[2], 5); e.r[0] = 0; return True
        def cl(e):
            self.fs.log.append(("close", 0, 0, 0, e.r[14], 0)); e.w32(e.r[2], 0); e.r[0] = 0; return True
        h[0x3148D0] = op; h[0x314C30] = cl
        def dec(e):                                 # 2D08AC(info, bufs, params, out)
            r = e.r
            src, dst = e.r32(r[1]), e.r32(r[1] + 4)
            hd = e.read_bytes(src + 0x40000000, 4) if src < 0x40000000 else e.read_bytes(src, 4)
            w, hh = e.r32(r[2] + 0x18), e.r32(r[2] + 0x1C)
            self.dec.append(dict(src=src, dst=dst, first=hd.hex(), w=w, h=hh, samp=e.r32(r[0]),
                                 params=[e.r32(r[2] + 4 * i) for i in range(19)], info=e.read_bytes(r[0], 0x18).hex(), lr=r[14]))
            e.w32(r[3], 0); r[0] = 0; return True
        h[0x2D08AC] = dec
        def sc(e):                                  # 2C9BD4(scaler block)
            p = e.r[0]
            self.scale.append([e.r32(p + 4 * i) for i in range(12)] + [e.r[14]])
            e.w32(p + 0x30, 0); e.r[0] = 0; return True
        h[0x2C9BD4] = sc
        def cb(e):                                  # 254E8(callback, data, len): answer to the GUI
            self.msg.append((e.r[0], [e.r32(e.r[1] + 4 * i) for i in range((e.r[2] + 3) // 4)])); e.r[0] = 0; return True
        h[0x254E8] = cb
        def dl(e): self.delay.append((e.r[0], e.r[14])); e.r[0] = 0; return True
        h[0x1967EC] = dl
        def sh(e): self.shown.append((e.r[0], [e.r16(e.r[1] + 2 * i) for i in range(4)])); return False
        h[0x127108] = sh
        def nokey(e): e.r[0] = 0; return True
        h[0x13D9C] = nokey                          # key check between two pieces: nothing pressed
        e.w32(0xC1409884, 0xFFFFFFFF)               # no file is open
        e.w32(0xC1409418, 1); e.w32(0xC1409414, 0)  # one folder ...
        e.w16(0xC14C48D4, 10); e.w32(0xC14093EC, 0) # ... with ten pictures, already selected
        e.w32(0xC1409408, 10)
        for i in range(10):
            e.w32(0xC1700100 + 4 * i, i)
            e.write_bytes(0x42B7F400 + 20 * i, name + b"\x20" + b"\0" * 8)
        if patch: patch(e)
        self.calls = e.calls = []

    def run(self, fn=0x79764, typ=0, flag=2, rect=None, cbk=0x1850B8, idx=0):
        e = self.e
        a = e.alloc(64)
        if rect is None:
            for i, v in enumerate((cbk, idx, typ, flag)): e.w32(a + 4 * i, v)
        else:
            e.w32(a, cbk); e.w32(a + 4, idx); e.w32(a + 8, typ)
            for i, v in enumerate(rect): e.w16(a + 12 + 2 * i, v)
            e.w32(a + 0x14, flag)
        try:
            e.call(fn, a); self.err = None
        except EmuError as x:
            self.err = "%s lr %#x" % (x, e.r[14])
        return self

    def report(self, title):
        rd = [x for x in self.fs.log if x[0] == "read"]
        c = collections.Counter(x[0] for x in self.fs.log)
        big = [x for x in rd if x[2] > 1024]
        print("== %s%s" % (title, "" if not self.err else "   EMU ERROR " + self.err))
        print("   files opened %d, directory checks %d, reads %d (%d bytes): %d small = %d bytes, %d large = %d bytes" % (
            c["open"], c["dirlist"], len(rd), sum(x[3] for x in rd), len(rd) - len(big), sum(x[3] for x in rd) - sum(x[3] for x in big),
            len(big), sum(x[3] for x in big)))
        if big: print("   large reads: first at %#x, last at %#x, end %#x" % (big[0][1], big[-1][1], big[-1][1] + big[-1][3]))
        for d in self.dec: print("   decode: src %#x (%s) -> %#x, output %d x %d, format word %#x (called from %x)" % (
            d["src"], d["first"], d["dst"], d["w"], d["h"], d["samp"], d["lr"]))
        for s in self.scale:
            print("   scaler: %#x -> %#x  source line %d x %d, part %d x %d at %d,%d  -> %d x %d (gaps %d %d) from %x" % (
                s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], s[8], s[9], s[10], s[11], s[12]))
        print("   answer to GUI:", [(hex(a), v) for a, v in self.msg], " shown rectangle:", self.shown, " delays:", self.delay, " insns", self.e.icount,
              " errors", self.fs.errors[:4])


if __name__ == "__main__":
    f = sys.argv[1]; fn = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x79764
    j = Job(f)
    if fn == 0x7A150: j.run(fn, 0, 0, (0, 0, 0x12A, 0x1C2))
    else: j.run(fn)
    j.report("%s job %x" % (f, fn))
