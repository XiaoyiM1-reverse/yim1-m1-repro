#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the second-stage IPL of the YI M1 off-line against a NAND model that
exists only in memory.  Nothing is written to disk and no image is built.

Real IPL code that is executed: main 0x23000408, partition checks, boot source
choice, .secinfo walk, section loader, decoder programming and the wait loop.
Replaced by models: board init 0x2300027C, NAND read 0x2300432C / 0x2300437C,
printf 0x2300302C, DMA fill 0x2300C570, timers, NAND state copy 0x2300986F.
The decompression block is modelled from its registers: when the wait loop
polls 0x30140280 the model takes source, destination, size and ring start from
what the IPL wrote to 0x301402C0..., decodes in software and sets bit 0x4000.
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m1codec as mc                                            # noqa: E402
from m1img import ROOT                                          # noqa: E402
from armemu import Emu, EmuError, PAGE                          # noqa: E402

FIRM = 0x10000012
BOOT = 0x10000010


class Halt(Exception):
    pass


class _NoImage:
    segs = ()


class IplEmu(Emu):
    """DRAM is visible at 0x0, 0x40000000 and 0xC0000000."""

    def __init__(self):
        super().__init__(image=_NoImage())

    def is_io(self, a):
        return 0x20000000 <= a < 0x40000000 and a >> 20 != 0x230      # 0x230xxxxx is the IPL's own RAM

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


def fmt(e, f, regs):
    """printf with the arguments of the IPL's printf (r1-r3, then stack)."""
    out, i = "", 0
    k = 0

    def arg():
        nonlocal k
        v = regs[k] if k < 3 else e.r32(e.r[13] + 4 * (k - 3))
        k += 1
        return v
    for m in re.finditer(r"%[-0-9l]*[dxsuc]|[^%]+|%", f):
        t = m.group(0)
        if t[0] == "%" and len(t) > 1:
            v = arg()
            if t[-1] == "s":
                b = bytearray()
                while e.r8(v + len(b)):
                    b.append(e.r8(v + len(b)))
                out += (t.replace("l", "")) % b.decode("latin1")
            else:
                out += t.replace("l", "").replace("u", "d") % v
        else:
            out += t
    return out


class Board:
    def __init__(self, main, ptbl, keys=(0, 0), power=(0, 0x100000), boot=None, read_fail=None,
                 selfrefresh=0, verbose=True, codec_fill=0, dram_fill=None):
        ipl = open(os.path.join(ROOT, "img", "ipl.bin"), "rb").read()
        self.ipl = ipl
        self.e = e = IplEmu()
        e.load(0x23000000, ipl[0x4000:0x11400])
        self.main, self.ptbl, self.boot = main, ptbl, boot
        self.keys, self.power, self.selfrefresh = keys, power, selfrefresh
        self.read_fail = read_fail
        self.log, self.reads, self.decodes = [], [], []
        self.verbose = verbose
        self.io = {}
        self.codec_fill = codec_fill
        self.parts = self.parse_ptbl(ptbl)
        e.max_insn = 30_000_000
        e.log_w = self.on_write
        e.io_read = self.on_io
        for va, fn in ((0x2300027C, self.h_init), (0x2300432C, self.h_read), (0x2300437C, self.h_ptbl),
                       (0x2300302C, self.h_printf), (0x2300C570, self.h_fill), (0x23002E90, self.h_ret0),
                       (0x23002AB4, self.h_ret0), (0x23002B28, self.h_ret0), (0x23002C7C, self.h_ret0),
                       (0x23002E08, self.h_ret0), (0x230048D8, self.h_ret0), (0x230048C0, self.h_ret0),
                       (0x2300986E, self.h_nand), (0x2300C620, self.h_ret0), (0x23000398, self.h_ret0)):
            e.hooks[va] = fn
        for va in (0x23000470, 0x23000540, 0x23000550, 0x23000558):
            e.code_hooks[va] = self.h_dead
        e.hooks[0] = self.h_entry

    @staticmethod
    def parse_ptbl(b):
        if b[:4] != b"@PEI":
            return []
        n = struct.unpack_from("<I", b, 8)[0]
        return [struct.unpack_from("<6I", b, 12 + 24 * i) for i in range(min(n, 0x20))]

    # hooks ---------------------------------------------------------------
    def say(self, s):
        self.log.append(s)
        if self.verbose:
            print("    " + s)

    def h_ret0(self, e):
        e.r[0] = 0
        return True

    def h_init(self, e):
        ctx, media = e.r[0], e.r[1]
        e.write_bytes(ctx, self.ipl[0x1F000:0x1F158])       # HDI, as 0x230002F8 copies it
        for off, v in ((0, 1), (4, 0x230042F4), (8, 0x2300431C), (0x18, 0x2300437C),
                       (0x20, 0x2300432C), (0x24, 0x2300986F)):
            e.w32(media + off, v)
        e.r[0] = 0
        return True

    def sectors(self, lba, n):
        """Bytes of the NAND model; everything unknown is 0xFF (erased)."""
        out = bytearray(b"\xff" * (n * 512))
        for typ, attr, flag, load, start, ln in self.parts:
            src = {FIRM: self.main, BOOT: self.boot}.get(typ)
            if src is None:
                continue
            for i in range(n):
                s = lba + i - start
                if 0 <= s < ln and s * 512 < len(src):
                    d = src[s * 512:s * 512 + 512]
                    out[i * 512:i * 512 + len(d)] = d
        return bytes(out)

    def h_read(self, e):
        lba, n, dst = e.r[0], e.r[1], e.r[2]
        fail = self.read_fail(lba, n, dst) if self.read_fail else False
        self.reads.append((lba, n, dst, bool(fail)))
        good = n if not fail else fail - 1                  # fail = 1 + sectors delivered before the error
        if good:
            e.load(dst, self.sectors(lba, good))
        e.r[0] = 1 if fail else 0
        return True

    def h_ptbl(self, e):
        e.load(e.r[0], self.ptbl[:1024].ljust(1024, b"\xff"))
        e.r[0] = 0
        return True

    def h_printf(self, e):
        a = e.r[0]
        b = bytearray()
        while e.r8(a + len(b)):
            b.append(e.r8(a + len(b)))
        self.say("printf: " + fmt(e, b.decode("latin1"), [e.r[1], e.r[2], e.r[3]]).rstrip())
        e.r[0] = 0
        return True

    def h_fill(self, e):
        p = e.r[0]
        addr, size, val = e.r32(p), e.r32(p + 4), e.r32(p + 8)
        self.say("memfill %#x size %#x value %#x" % (addr, size, val))
        e.r[0] = 0
        return True

    def h_nand(self, e):
        self.say("NAND state copied to %#x" % e.r[0])
        return True

    def h_dead(self, e):
        raise Halt("endless loop at %#x" % e.pc)

    def h_entry(self, e):
        raise Halt("jump to MAIN entry 0x0")

    # MMIO ----------------------------------------------------------------
    def on_write(self, a, sz, v, pc):
        if 0x30140000 <= a < 0x30141000 or a in (0x30002214, 0x30001190, 0x30002210):
            self.io[a] = v
            self.decodes.append(("w", pc, a, sz, v))

    def on_io(self, a, sz):
        if a == 0x22000308:                 # power-on cause, low word: must be 0 for the key check
            return self.power[0]
        if a == 0x2200030C:                 # power-on cause, high word: 0x100000 (bit 19 ignored)
            return self.power[1]
        if a == 0x22000314:
            return self.keys[0]
        if a == 0x22000310:
            return self.keys[1]
        if a == 0x22000280:
            return self.selfrefresh
        if a == 0x30140280:
            if self.io.get("run"):
                self.run_decoder()
            return 0x4000 if self.io.get("done") else 0
        if a == 0x301402C0:
            self.io["run"] = True
            return self.io.get(a, 0)
        return self.io.get(a, 0)

    def run_decoder(self):
        r = lambda o: self.io.get(0x301402C0 + o, 0)
        src = ((r(8) << 16 | r(0xC)) << 3) + 0x40000000
        dst = ((r(0x10) << 16 | r(0x14)) << 3) + 0x40000000
        size = r(0x24) << 16 | r(0x28)
        start = r(0x5C)
        out = bytearray()
        ring = bytearray(4096)
        pos = start
        e = self.e
        blob = e.read_bytes(src, 0x700000)
        i = 0
        while len(out) < size:
            flag = blob[i]
            i += 1
            for b in range(8):
                if len(out) >= size:
                    break
                if flag >> b & 1:
                    c = blob[i]
                    i += 1
                    out.append(c)
                    ring[pos] = c
                    pos = (pos + 1) & 0xFFF
                else:
                    b0, b1 = blob[i], blob[i + 1]
                    i += 2
                    s = b0 | (b1 & 0xF0) << 4
                    for k in range((b1 & 15) + 3):
                        c = ring[(s + k) & 0xFFF]
                        out.append(c)
                        ring[pos] = c
                        pos = (pos + 1) & 0xFFF
        e.load(dst, bytes(out[:size]))
        self.io["run"], self.io["done"] = False, True
        got = sum(n * 512 for lba, n, d, f in self.reads[-2:] if 0x43000000 <= d < 0x44000000 and not f)
        self.say("decoder: src %#x dst %#x size %#x ring start %#x control %#x -> used %#x input bytes, overshoot %d%s"
                 % (src, dst, size, start, r(0), i, len(out) - size,
                    "" if i <= got else "  STARVED: only %#x bytes were read from NAND" % got))

    def boot_now(self):
        e = self.e
        try:
            e.call(0x23000408, sp=0xF0080000)
            res = "returned?"
        except Halt as h:
            res = str(h)
        except EmuError as x:
            res = "emulator error: %s" % x
        self.say("=> " + res)
        return res


def official():
    fw = mc.Firmware(open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb").read())
    return bytes(fw.rec("MAIN").body), bytes(fw.rec("PTBL").body)


if __name__ == "__main__":
    main, ptbl = official()
    b = Board(main, ptbl)
    b.boot_now()
    print("  reads:")
    for lba, n, dst, f in b.reads:
        print("    sector %#x +%#x -> %#x (%#x bytes, offset in FIRM %#x)" % (lba, n, dst, n * 512, (lba - 0x2040000 // 512) * 512))
    for nme, va in (("vector_secinfo", 0), ("text", 0x2000), ("rodata", 0x43F800), ("data", 0xC09B0000)):
        ref = open(os.path.join(ROOT, "img", nme + ".bin"), "rb").read()
        got = b.e.read_bytes(va, len(ref))
        bad = [i for i in range(len(ref)) if ref[i] != got[i]]
        print("  %-15s VA %#x %#x bytes: %s" % (nme, va, len(ref), "identical" if not bad else "%d differ, first %#x" % (len(bad), bad[0])))
