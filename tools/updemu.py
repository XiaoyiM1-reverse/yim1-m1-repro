#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the update path of the YI M1 main program off-line against a NAND model
that exists only in memory.  Nothing is written to disk, no image is built.

Real code that is executed: header pre-check 0x11011C, updater 0x10FE64 with
parser 0x10F954, record dispatcher 0x10F6BC, writer 0x10F644/0x10F46C/0x10F3CC,
the whole block device layer (0x311E34, 0x312238, 0x312254, 0x312280, 0x312290,
0x2332F4..., 0x235138...0x235DC0, partition table 0x23494C).
Replaced by models: the flash driver entry points 0x9C00 (partition table
page), 0xAEB4 (sector read), 0xBEEC / 0xC234 (sector write), 0x9C78 (erase),
0x9F34 / 0x9E98 (raw read / write of the first block = drive 0x64), the file
system functions, locks, sleeps, settings save and screen output.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m1img import ROOT, Image                                   # noqa: E402
from armemu import Emu, EmuError, PAGE                          # noqa: E402


class PowerCut(Exception):
    pass


class Finished(Exception):
    pass


class MainEmu(Emu):
    """DRAM is visible at 0x0, 0x40000000 and 0xC0000000."""

    def _page(self, p):
        g = self.pages.get(p)
        if g is not None:
            return g
        a = p << PAGE
        top = a >> 28
        if top in (0, 1):
            c = p | 0x40000000 >> PAGE
        elif top in (0xC, 0xD):
            c = p - (0x80000000 >> PAGE)
        else:
            c = p
        g = self.pages.get(c)
        if g is None:
            g = self.pages[c] = bytearray(1 << PAGE)
        self.pages[p] = g
        return g


class Nand:
    """sector addressed (512 bytes); only touched 128 KiB blocks are stored"""

    def __init__(self):
        self.b = {}

    def _blk(self, n):
        return self.b.setdefault(n, bytearray(b"\xff" * 0x20000))

    def read(self, lba, n):
        out = bytearray()
        while n:
            k = min(n, 0x100 - (lba & 0xFF))
            o = (lba & 0xFF) * 512
            blk = self.b.get(lba >> 8)
            out += blk[o:o + k * 512] if blk is not None else b"\xff" * (k * 512)
            lba += k
            n -= k
        return bytes(out)

    def write(self, lba, d):
        i = 0
        while i < len(d):
            k = min(len(d) - i, (0x100 - (lba & 0xFF)) * 512)
            o = (lba & 0xFF) * 512
            self._blk(lba >> 8)[o:o + k] = d[i:i + k]
            lba += k // 512
            i += k


class Cam:
    def __init__(self, package, installed_ptbl=None, installed_ipl=None, verbose=True, fast=True,
                 battery=(100, 0), cut_after=None, write_fail=None, flip_on_write=None, firm=None):
        self.e = e = MainEmu()
        self.pkg = package
        self.fast = fast
        self.verbose = verbose
        self.nand = Nand()
        self.ipl_raw = bytearray(installed_ipl if installed_ipl is not None
                                 else open(os.path.join(ROOT, "img", "ipl.bin"), "rb").read())
        self.ptbl = bytearray(installed_ptbl if installed_ptbl is not None
                              else open(os.path.join(ROOT, "img", "ptbl.bin"), "rb").read())
        self.log, self.ops, self.msgs = [], [], []
        self.cut_after = cut_after            # raise PowerCut after this many flash writes
        self.write_fail = write_fail          # f(kind, lba, n) -> True = driver reports an error
        self.flip = flip_on_write             # f(kind, lba, bytes) -> bytes actually stored
        self.nwr = 0
        e.max_insn = 400_000_000
        self.firm_lba = struct.unpack_from("<I", self.find_part(0x10000012), 0)[0]        # sectors
        if firm is not None:
            for off, d in firm:
                self.nand.write(self.firm_lba + off // 512, d + b"\0" * (-len(d) % 512))
        H = e.hooks
        for va in (0xAA7C, 0xAE58, 0x198ECC, 0x198D44, 0x2342FC, 0x234304, 0x2338EC, 0x234154, 0x1967EC, 0x18E9A8,
                   0x195670, 0x1957EC):
            H[va] = self.ret(0)
        # flash driver
        H[0x9C00] = self.h_ptbl
        H[0xAEB4] = self.h_rd
        H[0xBEEC] = self.h_wr
        H[0xC234] = self.h_wr
        H[0x9C78] = self.h_erase
        H[0x9F34] = self.h_rawrd
        H[0x9E98] = self.h_rawwr
        # file system
        H[0xF0A54] = self.ret(0)
        H[0xF000C] = self.ret(0)
        H[0xEFFC8] = self.ret(0)
        H[0xF1BA4] = self.ret(1)
        H[0xF1EF8] = self.ret(0)
        H[0xF29CC] = self.ret(0)
        H[0xF00E4] = self.h_fsize
        H[0xF2000] = self.h_fread
        # user interface, settings, power
        H[0x1F2C8] = self.h_msg
        H[0xF4844] = self.ret(0)
        H[0x10FDD4] = self.h_done
        H[0x116544] = self.ret(0)
        H[0x11654C] = self.ret(0)
        e.io_read = lambda a, sz: 0
        if fast:
            e.code_hooks[0x10FA14] = self.k_sum_main
            e.code_hooks[0x10FB4C] = self.k_sum_rec
            e.code_hooks[0x10F430] = self.k_verify
            e.hooks[0xF410] = self.h_wordsum
            e.code_hooks[0x2EA24] = self.k_nd1_sector
        e.w32(0xC1401074 + 0x50, battery[0])
        e.w32(0xC1401074 + 0x54, battery[1])
        self.pos = 0
        # partition table as the driver loads it at start-up
        r = e.call(0x2358D0)
        self.say("driver start 0x2358D0 -> %d" % (r - (1 << 32) if r >> 31 else r))

    # ---------------------------------------------------------------- tools
    def find_part(self, ty):
        n = struct.unpack_from("<I", self.ptbl, 8)[0]
        for i in range(n):
            t = struct.unpack_from("<6I", self.ptbl, 12 + 24 * i)
            if t[0] == ty:
                return struct.pack("<2I", t[4], t[5])
        return struct.pack("<2I", 0, 0)

    def say(self, s):
        self.log.append(s)
        if self.verbose:
            print("   ", s)

    def ret(self, v):
        def f(e):
            e.r[0] = v & 0xFFFFFFFF
            return True
        return f

    # --------------------------------------------------------------- hooks
    def tick(self, s):
        self.nwr += 1
        self.ops.append(s)
        if self.cut_after is not None and self.nwr >= self.cut_after:
            raise PowerCut(s)

    def h_ptbl(self, e):
        op, a1, a2, buf = e.r[:4]
        if op == 0:
            e.write_bytes(buf, bytes(self.ptbl[:0x400]))
            e.r[0] = 0
        else:
            d = e.read_bytes(buf, 0x400)
            self.ptbl[:0x400] = d
            self.say("flash: PTBL page written")
            e.r[0] = 0
            self.tick("PTBL")
        return True

    def h_rd(self, e):
        lba, n, buf = e.r[:3]
        e.write_bytes(buf, self.nand.read(lba, n))
        e.r[0] = 0
        return True

    def h_wr(self, e):
        lba, n, buf = e.r[:3]
        d = e.read_bytes(buf, n * 512)
        kind = "all 00" if d.count(0) == len(d) else "all FF" if d.count(0xFF) == len(d) else "data"
        rel = lba - self.firm_lba
        if self.write_fail and self.write_fail("wr", rel, n):
            self.say("flash: write FIRM+%#x n=%#x reports an error" % (rel, n))
            e.r[0] = 0xFFFFFFFF
            return True
        if self.flip:
            d = self.flip("wr", rel, d)
        self.nand.write(lba, d)
        e.r[0] = 0
        self.tick("write FIRM sector %#x n=%#x (%s)" % (rel, n, kind))
        return True

    def h_erase(self, e):
        self.say("flash: erase block %#x n=%#x" % (e.r[0], e.r[1]))
        e.r[0] = 0
        self.tick("erase")
        return True

    def h_rawrd(self, e):
        s, buf = e.r[:2]
        e.write_bytes(buf, bytes(self.ipl_raw[s * 512:s * 512 + 512]))
        e.r[0] = 0
        return True

    def h_rawwr(self, e):
        a, b, n = e.r[:3]
        d = e.read_bytes(a, 0x4000) + e.read_bytes(b, n * 512)
        self.ipl_raw[:len(d)] = d
        self.say("flash: raw first block (IPL) written, %#x bytes" % len(d))
        e.r[0] = 0
        self.tick("IPL")
        return True

    def h_fsize(self, e):
        e.r[0] = len(self.pkg)
        return True

    def h_fread(self, e):
        dst, n = e.r[:2]
        e.write_bytes(dst, self.pkg[:n])
        self.say("file: read %#x bytes to %#x" % (min(n, len(self.pkg)), dst))
        e.r[0] = 1
        return True

    def h_msg(self, e):
        self.msgs.append(e.r[0])
        self.say("message/error code %#x (from %#x)" % (e.r[0], e.r[14]))
        e.r[0] = 0
        return True

    def h_done(self, e):
        self.say("success: 0x10FDD4 entered (restart / power off, never returns)")
        raise Finished()

    def k_sum_main(self, e):
        r = e.r
        n, a = r[11], r[0]
        r[10] = (r[10] + sum(e.read_bytes(a, n))) & 0xFFFFFFFF
        r[0], r[11] = a + n, 0
        self.say("sum over %#x bytes at %#x = %d" % (n, a, r[10]))

    def k_sum_rec(self, e):
        r = e.r
        n, a = r[2], r[0]
        r[1] = (r[1] + sum(e.read_bytes(a, n))) & 0xFFFFFFFF
        r[0], r[2] = a + n, 0
        self.say("sum over %#x bytes at %#x = %d" % (n, a, r[1]))

    def h_wordsum(self, e):
        """0xF410(ptr, count) = 32-bit sum of words; the real loop was run once and gives the same"""
        r = e.r
        n = r[1]
        r[0] = sum(struct.unpack("<%dI" % n, e.read_bytes(r[0], 4 * n))) & 0xFFFFFFFF
        return True

    def k_nd1_sector(self, e):
        """inner loop 0x2EA24..0x2EA38: r6 += word, 128 words"""
        r = e.r
        if r[0] == 0:
            w = struct.unpack("<127I", e.read_bytes(r[4], 508))
            r[6] = (r[6] + sum(w)) & 0xFFFFFFFF
            r[4] += 508
            r[0] = 127

    def k_verify(self, e):
        """skip the word compare loop for the part of the chunk that is equal"""
        r = e.r
        left = (r[5] << 7) - r[0]
        a, b = e.read_bytes(r[4], left * 4), e.read_bytes(r[7], left * 4)
        if a == b and left > 1:
            k = left - 1
            r[0] += k
            r[4] += 4 * k
            r[7] += 4 * k

    # ---------------------------------------------------------------- runs
    def precheck(self, mode=0):
        r = self.e.call(0x11011C, mode)
        return r - (1 << 32) if r >> 31 else r

    def update(self, mode=0):
        try:
            r = self.e.call(0x10FE64, mode)
        except Finished:
            return "finished"
        except PowerCut as x:
            return "power cut after: %s" % x
        return r - (1 << 32) if r >> 31 else r

    def firm(self, off, n):
        s = self.nand.read(self.firm_lba + off // 512, (n + (off & 511) + 511) // 512)
        return s[off & 511:(off & 511) + n]


def official():
    return open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb").read()


if __name__ == "__main__":
    c = Cam(official())
    print("pre-check:", c.precheck())
    print("update   :", c.update())
    for s in c.ops:
        print("     ", s)
