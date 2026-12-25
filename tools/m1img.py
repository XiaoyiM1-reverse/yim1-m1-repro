#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Address-space view of the unpacked 3.2-cn main program.

  .text   0x00002000   .rodata 0x0043F800   .data 0xC09B0000
  .bss    0xC1400000 (zero at boot, not in the file)
"""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB  # noqa: E402

SEGS = [
    ("vec", 0x0, "vector_secinfo.bin"),
    ("text", 0x2000, "text.bin"),
    ("rodata", 0x43F800, "rodata.bin"),
    ("data", 0xC09B0000, "data.bin"),
]


class Image:
    def __init__(self, override=None):
        self.segs = []
        for n, va, fn in SEGS:
            p = os.path.join(ROOT, "img", fn)
            if not os.path.exists(p):
                sys.exit("img/%s is missing: run build_all.py with your own copy of the official firmware first" % fn)
            d = open(p, "rb").read()
            if override and n in override:
                d = override[n]
            self.segs.append((n, va, d))
        self.arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)
        self.thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def seg(self, va):
        for n, base, d in self.segs:
            if base <= va < base + len(d):
                return n, base, d
        return None

    def read(self, va, n):
        s = self.seg(va)
        if not s:
            return None
        o = va - s[1]
        return s[2][o:o + n]

    def u8(self, va):
        b = self.read(va, 1)
        return b[0] if b else None

    def s8(self, va):
        b = self.read(va, 1)
        return struct.unpack("<b", b)[0] if b else None

    def u16(self, va):
        b = self.read(va, 2)
        return struct.unpack("<H", b)[0] if b and len(b) == 2 else None

    def u32(self, va):
        b = self.read(va, 4)
        return struct.unpack("<I", b)[0] if b and len(b) == 4 else None

    def cstr(self, va, maxlen=200):
        b = self.read(va, maxlen)
        if not b:
            return None
        e = b.find(b"\0")
        return b[:e if e >= 0 else maxlen]

    def text_at(self, va, minlen=3):
        c = self.cstr(va, 80)
        if c and len(c) >= minlen and all(32 <= x < 127 or x in (9, 10, 13) for x in c):
            return c.decode("latin1")
        return None

    def find(self, pat, seg=None):
        out = []
        for n, base, d in self.segs:
            if seg and n != seg:
                continue
            i = d.find(pat)
            while i >= 0:
                out.append(base + i)
                i = d.find(pat, i + 1)
        return out

    def find_word(self, v, seg=None):
        return [a for a in self.find(struct.pack("<I", v & 0xFFFFFFFF), seg) if a % 4 == 0]


def ror(v, r):
    r &= 31
    return ((v >> r) | (v << (32 - r))) & 0xFFFFFFFF if r else v
