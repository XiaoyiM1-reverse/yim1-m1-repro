#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent check of a finished firmware.bin against the official 3.2-cn.

Shares no code with the patcher.  The unpacker below follows the hardware
description literally: a 4096-byte ring, write position starting at 0xFEE, one
byte at a time.  Exit code 0 only if every rule holds.

  verify_fw.py NEW.bin [--official OFFICIAL.bin] [--list N]
"""
import argparse
import hashlib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHA = "92b3f1fda39e37351432d19d0167879f477eb71713a8fbc94b3ba2141ca404e4"
SEG = [("text", 0x2000, 0x2F910C, 0x2FB800, 0x43D438, 0x00002000),
       ("rodata", 0x2FB800, 0x3EEF74, 0x6EA800, 0x570618, 0x0043F800),
       ("data", 0x6EA800, 0x01C819, 0x707800, 0x052E50, 0xC09B0000)]
errors = []


def need(ok, text):
    print(("  ok    " if ok else "  FAIL  ") + text)
    if not ok:
        errors.append(text)


def split(d):
    out, p = [], 0
    while p < len(d):
        h = d[p:p + 256]
        m = re.search(rb"LENGTH=(\d+)", h)
        n = int(m.group(1))
        out.append((h, d[p + 256:p + 256 + n]))
        p += 256 + n
    return out, p


def unpack(src):
    """-> (bytes, min distance, max distance, set of near pairs, reads of
    slots that were never written, number of unused bytes at the end)"""
    ring = bytearray(4096)
    written = bytearray(4096)
    w = 0xFEE
    out = bytearray()
    i, n = 0, len(src)
    dmin, dmax, near, bad = 1 << 30, 0, set(), 0
    while i < n:
        flags = src[i]
        i += 1
        for b in range(8):
            if i >= n:
                break
            if flags >> b & 1:
                c = src[i]
                i += 1
                out.append(c)
                ring[w] = c
                written[w] = 1
                w = (w + 1) & 4095
            else:
                if i + 1 >= n:
                    i = n
                    break
                lo, hi = src[i], src[i + 1]
                i += 2
                s = lo | (hi & 0xF0) << 4
                k = (hi & 15) + 3
                d = (w - s) & 4095 or 4096
                if d < dmin: dmin = d
                if d > dmax: dmax = d
                if d < 64: near.add((d, k))
                for _ in range(k):
                    if not written[s]: bad += 1
                    c = ring[s]
                    out.append(c)
                    ring[w] = c
                    written[w] = 1
                    s = (s + 1) & 4095
                    w = (w + 1) & 4095
    return bytes(out), dmin, dmax, near, bad


def runs(a, b, gap=8):
    out = []
    if len(a) != len(b):
        return None
    step = 4096
    for o in range(0, len(a), step):
        if a[o:o + step] != b[o:o + step]:
            for k in range(o, min(len(a), o + step)):
                if a[k] != b[k]:
                    if out and k - out[-1][1] <= gap:
                        out[-1][1] = k + 1
                    else:
                        out.append([k, k + 1])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("new")
    ap.add_argument("--official", default=os.path.join(ROOT, "official", "firmware_3.2-cn.bin"))
    ap.add_argument("--list", type=int, default=60)
    a = ap.parse_args()
    off = open(a.official, "rb").read()
    new = open(a.new, "rb").read()
    print("file", a.new)
    print("sha256", hashlib.sha256(new).hexdigest())
    need(hashlib.sha256(off).hexdigest() == SHA, "reference is the official 3.2-cn")
    need(len(new) == len(off), "size %d" % len(new))
    ro, _ = split(off)
    rn, end = split(new)
    need(end == len(new) and len(rn) == len(ro), "4 records")
    for (h0, b0), (h1, b1) in zip(ro, rn):
        s0 = re.search(rb"SUM=(\d+)", h0).group(1)
        s1 = re.search(rb"SUM=(\d+)", h1).group(1)
        line = h1.split(b"\r\n")[0].decode()
        need(int(s1) == sum(b1) & 0xFFFFFFFF, "SUM matches: " + line)
        need(h0.replace(b"SUM=" + s0, b"").rstrip() == h1.replace(b"SUM=" + s1, b"").rstrip(),
             "header unchanged apart from SUM")
        need(len(b0) == len(b1), "record length unchanged")
    need(rn[2][1] == ro[2][1], "IPL (boot loader) identical")
    need(rn[3][1] == ro[3][1], "PTBL (partition table) identical")
    m0, m1 = ro[0][1], rn[0][1]
    need(m0[:0x2000] == m1[:0x2000], "vectors and .secinfo identical")
    print("  .. ND1 resources")
    r = runs(ro[1][1], rn[1][1])
    print("     %d changed ranges, %d bytes" % (len(r), sum(b - a_ for a_, b in r)))
    for x, y in r[:a.list]:
        print("       nd1 %#08x..%#08x  %3d bytes" % (x, y, y - x))
    near_ok = set()
    parts = []
    for name, o, c, e, size, va in SEG:
        parts.append(unpack(m0[o:o + c]))
        near_ok |= parts[-1][3]
    for (name, o, c, e, size, va), ref in zip(SEG, parts):
        need(m0[o + c:e] == m1[o + c:e], ".%s: padding after the stream identical" % name)
        same = m0[o:o + c] == m1[o:o + c]
        if same:
            need(True, ".%s: compressed stream identical to the official one" % name)
            continue
        u = unpack(m1[o:o + c])
        need(len(u[0]) == len(ref[0]) and u[0][size:] == ref[0][size:], ".%s: unpacked length %d" % (name, len(u[0])))
        need(u[4] == 0, ".%s: no match reads an unwritten slot" % name)
        need(u[1] >= 3 and u[2] <= 4077, ".%s: distances %d..%d" % (name, u[1], u[2]))
        need(u[3] <= near_ok, ".%s: every short match has a precedent" % name)
        n = sum(1 for p, q in zip(m0[o:o + c], m1[o:o + c]) if p != q)
        r = runs(ref[0], u[0])
        print("     stream: %d of %d bytes differ; data: %d changed ranges, %d bytes" % (
            n, c, len(r), sum(1 for x, y in r for k in range(x, y) if ref[0][k] != u[0][k])))
        for x, y in r[:a.list]:
            print("       .%s %#010x..%#010x  %3d bytes  %s -> %s" % (
                name, va + x, va + y, y - x, ref[0][x:y][:12].hex(), u[0][x:y][:12].hex()))
        if len(r) > a.list:
            print("       ... %d more" % (len(r) - a.list))
    print("RESULT", "OK" if not errors else "%d PROBLEM(S)" % len(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
