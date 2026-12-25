#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""YI M1 firmware container + LZSS token codec.

The main program is unpacked by a hardware block in the SoC, driven by the IPL.
There is no public description of that block, so this module works at *token*
level: it can parse an official stream into tokens and serialise it back
bit-for-bit.  Edits are made to individual tokens and every new token has to
stay inside the parameter space that the official streams already use.

Stream format
  flag byte, LSB first: 1 = literal (1 byte), 0 = match (2 bytes)
  match: slot = b0 | (b1 & 0xF0) << 4     absolute slot in a 4096 byte ring
         len  = (b1 & 0x0F) + 3           3..18
  first output byte goes to ring slot 0xFEE (the IPL writes 0xFEE to 0x3014031C)
  copies are byte by byte, so overlapping matches repeat freshly written data
"""
import re
import struct
import hashlib

HDR = 0x100
RING = 0x1000
START = 0xFEE

OFFICIAL_SHA256 = "92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4"

# name, VA, raw size, offset in record 0, stream length from .secinfo, slot end
STREAMS = {
    "text":   dict(va=0x00002000, size=0x43D438, off=0x002000, clen=0x2F910C, end=0x2FB800),
    "rodata": dict(va=0x0043F800, size=0x570618, off=0x2FB800, clen=0x3EEF74, end=0x6EA800),
    "data":   dict(va=0xC09B0000, size=0x052E50, off=0x6EA800, clen=0x01C819, end=0x707800),
}


def sha256(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ container
class Record:
    def __init__(self, header, body):
        self.header = bytes(header)
        self.body = bytearray(body)

    @property
    def line(self):
        return self.header.split(b"\r\n", 1)[0].decode("ascii")

    @property
    def rid(self):
        m = re.match(r"([A-Z0-9]+) +LENGTH=", self.line)
        return m.group(1) if m else "MAIN"

    @property
    def sum_field(self):
        return int(re.search(r"SUM=(\d+)", self.line).group(1))

    def calc_sum(self):
        return sum(self.body) & 0xFFFFFFFF

    def with_sum(self):
        """Header with the SUM field replaced, everything else untouched."""
        old = b"SUM=%d" % self.sum_field
        new = b"SUM=%d" % self.calc_sum()
        h = self.header.replace(old, new, 1)
        if len(new) < len(old):            # keep the 0x100 byte size
            h = h + b" " * (len(old) - len(new))
        elif len(new) > len(old):
            extra = len(new) - len(old)
            if h[-extra:].strip():
                raise ValueError("no room in header")
            h = h[:-extra]
        assert len(h) == HDR
        return h


class Firmware:
    def __init__(self, data):
        self.records = []
        p = 0
        while p < len(data):
            h = data[p:p + HDR]
            n = int(re.search(rb"LENGTH=(\d+)", h).group(1))
            body = data[p + HDR:p + HDR + n]
            if len(body) != n:
                raise ValueError("truncated record")
            self.records.append(Record(h, body))
            p += HDR + n

    def rec(self, rid):
        return next(r for r in self.records if r.rid == rid)

    def check(self):
        return [(r.rid, r.sum_field, r.calc_sum()) for r in self.records]

    def stream(self, name):
        s = STREAMS[name]
        return bytes(self.rec("MAIN").body[s["off"]:s["off"] + s["clen"]])

    def build(self):
        return b"".join(r.with_sum() + bytes(r.body) for r in self.records)


# --------------------------------------------------------------------- tokens
# A token is an int:   literal -> value (0..255)
#                      match   -> 0x10000 | b0 | b1 << 8
def parse(stream):
    """-> list of tokens.  Only whole tokens; trailing unused flag bits are
    returned separately so that serialise() restores the stream exactly."""
    toks = []
    i, n = 0, len(stream)
    tail_flag = None
    while i < n:
        flag = stream[i]
        i += 1
        for bit in range(8):
            if i >= n:
                tail_flag = (flag, bit)
                break
            if flag >> bit & 1:
                toks.append(stream[i])
                i += 1
            else:
                if i + 1 >= n:
                    tail_flag = (flag, bit, stream[i:])
                    i = n
                    break
                toks.append(0x10000 | stream[i] | stream[i + 1] << 8)
                i += 2
    return toks, tail_flag


def serialise(toks, tail_flag=None):
    out = bytearray()
    n = len(toks)
    for g in range(0, n, 8):
        grp = toks[g:g + 8]
        flag = 0
        body = bytearray()
        for bit, t in enumerate(grp):
            if t < 0x10000:
                flag |= 1 << bit
                body.append(t)
            else:
                body.append(t & 0xFF)
                body.append(t >> 8 & 0xFF)
        if len(grp) < 8 and tail_flag is not None:
            f0, used = tail_flag[0], tail_flag[1]
            if used != len(grp):
                raise ValueError("tail alignment changed")
            mask = (0xFF << used) & 0xFF
            flag |= f0 & mask
            if len(tail_flag) > 2:
                body += tail_flag[2]
        out.append(flag)
        out += body
    if tail_flag is not None and n % 8 == 0:
        # the stream stops right after a flag byte (or inside its first token)
        if tail_flag[1] != 0:
            raise ValueError("tail alignment changed")
        out.append(tail_flag[0])
        if len(tail_flag) > 2:
            out += tail_flag[2]
    return bytes(out)


def match_fields(t):
    b0, b1 = t & 0xFF, t >> 8 & 0xFF
    return b0 | (b1 & 0xF0) << 4, (b1 & 0x0F) + 3


def make_match(slot, length):
    return 0x10000 | slot & 0xFF | ((slot >> 4 & 0xF0) | (length - 3)) << 8


def decode(toks, limit=None, fill=None):
    """Byte-by-byte decoder.  fill=None raises when a match reads a slot that
    was never written, which is the property the hardware must not depend on."""
    out = bytearray()
    for t in toks:
        if t < 0x10000:
            out.append(t)
        else:
            slot, ln = match_fields(t)
            p = len(out)
            dist = (START + p - slot) & 0xFFF or RING
            if dist > p:
                if fill is None:
                    raise ValueError("match at output %#x reads unwritten slot %#x" % (p, slot))
                for k in range(ln):
                    s = p + k - dist
                    out.append(out[s] if s >= 0 else fill)
                continue
            if dist >= ln:
                out += out[p - dist:p - dist + ln]
            else:
                for k in range(ln):
                    out.append(out[p + k - dist])
    return bytes(out if limit is None else out[:limit])


def token_len(t):
    return 1 if t < 0x10000 else (t >> 8 & 0x0F) + 3


def token_dist(t, pos):
    slot = (t & 0xFF) | (t >> 8 & 0xF0) << 4
    return (START + pos - slot) & 0xFFF or RING
