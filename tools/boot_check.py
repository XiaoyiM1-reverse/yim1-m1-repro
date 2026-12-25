#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pre-flight test of a finished YI M1 package (firmware.bin) by running the camera's own code on it.

  boot_check.py NEW.bin [--quick]        exit code 0 only if nothing failed
  from boot_check import check; ok = check(open("NEW.bin", "rb").read())

Reads files, writes none.  verify_fw.py looks at the bytes; this tool runs the real code in the emulator:

  1 container    records, headers, lengths, IPL and PTBL against the official 3.2-cn.  Three forms are accepted: all
                 four records, MAIN + ND1 with the header list " ND1", or MAIN alone with an empty list
                 (the last two never touch the boot loader)
  2 streams      token rules of the three LZSS streams (distance, near pairs, unwritten slots, end of stream)
  3 flash        official 3.2-cn installed, NEW.bin flashed through the menu services (updater 0x10FE64);
                 then the same with a write error in MAIN and a second try in the same session
  4 boot         the real second-stage IPL loads the flash content of step 3; memory must equal the unpacked file
  5 roll back    NEW.bin running, official 3.2-cn flashed by the code of NEW.bin: menu and start-up path
  6 suspend      software decoder 0x323984 of NEW.bin on its own .data stream (used at a normal switch-off)
  7 ND1          language loader of NEW.bin on its own ND1, Chinese and English
  8 edits        every changed range against the rescue set (rescue_check.py)

What it cannot tell: limits of the hardware decoder that are not visible in the official streams, timing, and
whether an edit does the right thing in the camera."""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import iplemu as I                                              # noqa: E402
import updemu as U                                              # noqa: E402
import rescue_check as R                                        # noqa: E402

SEG = (("text", 0x2000, 0x2F910C, 0x2FB800, 0x43D438, 0x2000),
       ("rodata", 0x2FB800, 0x3EEF74, 0x6EA800, 0x570618, 0x43F800),
       ("data", 0x6EA800, 0x1C819, 0x707800, 0x52E50, 0xC09B0000))
ND1_LBA = 0xB000 * 512
LANGS = 3 * 512                                                 # index sector 3 of ND1 = language blocks
_Base = U.MainEmu


class Report:
    def __init__(self, verbose=True):
        self.bad, self.warn, self.verbose = [], [], verbose

    def need(self, ok, text):
        if not ok:
            self.bad.append(text)
        if self.verbose:
            print(("  ok    " if ok else "  FAIL  ") + text)
        return ok

    def note(self, text):
        self.warn.append(text)
        if self.verbose:
            print("  note  " + text)

    def head(self, text):
        if self.verbose:
            print(text)


def split(d):
    out, p = [], 0
    while p < len(d):
        h = bytes(d[p:p + 256])
        m = re.search(rb"LENGTH=(\d+)", h)
        if not m:
            raise ValueError("no LENGTH at %#x" % p)
        n = int(m.group(1))
        out.append((h, bytes(d[p + 256:p + 256 + n])))
        p += 256 + n
    return out


def unpack(src, size):
    """literal model of the decoder -> (bytes, input bytes used when `size` bytes are out, set of (d, len) with d < 64,
    smallest, largest distance, reads of unwritten slots)"""
    ring, done = bytearray(4096), bytearray(4096)
    w, out, i, n, used = 0xFEE, bytearray(), 0, len(src), None
    near, lo, hi, holes = set(), 9999, 0, 0
    while i < n:
        if used is None and len(out) >= size:                   # the decoder stops here, before the next flag byte
            used = i
        flags = src[i]
        i += 1
        for b in range(8):
            if used is None and len(out) >= size:
                used = i
            if i >= n:
                break
            if flags >> b & 1:
                c = src[i]
                i += 1
                out.append(c)
                ring[w] = c
                done[w] = 1
                w = w + 1 & 4095
            else:
                if i + 1 >= n:
                    i = n
                    break
                s, k = src[i] | (src[i + 1] & 0xF0) << 4, (src[i + 1] & 15) + 3
                i += 2
                d = w - s & 4095 or 4096
                lo, hi = min(lo, d), max(hi, d)
                if d < 64:
                    near.add((d, k))
                for _ in range(k):
                    holes += not done[s]
                    c = ring[s]
                    out.append(c)
                    ring[w] = c
                    done[w] = 1
                    s, w = s + 1 & 4095, w + 1 & 4095
    return bytes(out), used if used is not None else n, near, lo, hi, holes


def ranges(a, b, gap=3):
    out = []
    for o in range(0, max(len(a), len(b)), 4096):
        if a[o:o + 4096] != b[o:o + 4096]:
            for k in range(o, min(o + 4096, len(a), len(b))):
                if a[k] != b[k]:
                    if out and k - out[-1][1] <= gap:
                        out[-1][1] = k + 1
                    else:
                        out.append([k, k + 1])
    return out


def signed(v):
    return v - (1 << 32) if isinstance(v, int) and v >> 31 else v


class CodeOf:
    """with CodeOf(segments): the update harness runs the code of that firmware"""

    def __init__(self, segs):
        self.segs = segs

    def __enter__(self):
        U.MainEmu = lambda: _Base(override=self.segs)

    def __exit__(self, *a):
        U.MainEmu = _Base


def menu_update(package, main, nd1, cam=None, write_fail=None):
    """menu route: 0x126640 (length), 0x126688 (pre-check), 0x126880 (battery rule, updater mode 3)"""
    c = cam or U.Cam(package, verbose=False, battery=(80, 0), firm=[(0, main), (ND1_LBA, nd1)], write_fail=write_fail)
    e = c.e
    e.hooks[0x109FC8] = c.ret(0)                                # battery reader: keep the level given above
    e.write_bytes(0x4554500C, package)
    e.call(0x126640, len(package))
    a = signed(e.call(0x126688))
    try:
        b = signed(e.call(0x126880))
    except U.Finished:
        b = "finished"
    return a, b, c


def startup_update(package, main, nd1):
    import upd_startup as S
    r, texts, names, c = S.run(pkg=package, firm=[(0, main), (ND1_LBA, nd1)], battery=(80, 0))
    return r, c


def nd1_start(nd1, tag):
    """0x20BFC: flags that decide whether the interface has text"""
    c = U.Cam(b"\0" * 512, verbose=False, firm=[(ND1_LBA, nd1)])
    e = c.e
    p = e.alloc(64)
    e.write_bytes(p, b"LANG=" + tag + b"\0\0\0")
    lang = e.call(0x2E4A8, p)
    e.w8(0xC09B0CD0, 0xFF)
    for va in (0x2A320, 0xADB60, 0xE51AC):
        e.hooks[va] = c.ret(0)
    e.w32(0xC14038E4 + 0x2C, lang)
    e.call(0x20BFC)
    s, t = e.call(0x2EB70, 87), b""
    while s and len(t) < 60:
        q = e.read_bytes(s, 2)
        s += 2
        if q == b"\0\0":
            break
        t += q
    return e.r8(0xC14C7B09), e.r8(0xC150B288), e.call(0x2EB38), t.decode("utf-16-be", "replace")


def check(new, official=None, quick=False, verbose=True):
    rep = Report(verbose)
    need = rep.need
    off = official or U.official()
    ro = split(off)

    rep.head("1 container")
    try:
        rn = split(new)
    except (ValueError, IndexError) as x:
        need(False, "container can be split: %s" % x)
        return False, rep
    given = len(rn)
    short = given < 4
    want = sum(256 + len(b) for _, b in ro[:given])
    if not need(given in (1, 2, 4) and len(new) == want, "%d records, %d bytes" % (given, len(new))):
        return False, rep
    strip = lambda h: re.sub(rb"SUM=\d+", b"SUM=", h).rstrip()
    if short:
        rn = rn + ro[given:]                                    # not in the package; the camera keeps its own
        ro = [(ro[0][0].replace(b" ND1 IPL PTBL", b" ND1" * (given == 2)).ljust(256)[:256], ro[0][1])] + ro[1:]
    for k, ((h0, b0), (h1, b1)) in enumerate(zip(ro, rn)):
        name = ("MAIN", "ND1", "IPL", "PTBL")[k]
        need(strip(h0) == strip(h1) and len(h1) == 256 and len(b0) == len(b1), name + ": header text and length unchanged")
        need(int(re.search(rb"SUM=(\d+)", h1).group(1)) == sum(b1) & 0xFFFFFFFF, name + ": SUM correct")
    need(rn[2][1] == ro[2][1], "IPL " + ("not in the package" if short else "identical to the official one"))
    need(rn[3][1] == ro[3][1], "PTBL " + ("not in the package" if short else "identical to the official one"))
    m0, m1, n0, n1 = ro[0][1], rn[0][1], ro[1][1], rn[1][1]
    need(m0[:0x2000] == m1[:0x2000], "vectors and .secinfo identical")
    if rep.bad:
        return False, rep

    rep.head("2 streams")
    o_seg, n_seg, near_ok, near_new = {}, {}, set(), {}
    for name, o, c, end, size, va in SEG:
        r = unpack(m0[o:o + c], size)
        o_seg[name] = r[0]
        near_ok |= r[2]
    for name, o, c, end, size, va in SEG:
        need(m0[o + c:end] == m1[o + c:end], name + ": padding behind the stream unchanged")
        if m0[o:o + c] == m1[o:o + c]:
            n_seg[name] = o_seg[name]
            need(True, name + ": stream identical to the official one")
            continue
        out, used, near, lo, hi, holes = unpack(m1[o:o + c], size)
        n_seg[name] = out
        need(len(out) == len(o_seg[name]) and out[size:] == o_seg[name][size:], name + ": unpacked length %#x" % len(out))
        need(used == c - 1, name + ": the last wanted byte comes from input byte %#x of %#x" % (used, c))
        need(lo >= 3 and hi <= 4077, name + ": distances %d..%d" % (lo, hi))
        need(near <= near_ok, name + ": all near matches have a precedent %s" % (sorted(near - near_ok)[:6] or ""))
        need(holes == 0, name + ": no read of an unwritten slot")
    if rep.bad:
        return False, rep
    ref = {k: v[:s] for (k, _, _, _, s, _), v in zip(SEG, (n_seg["text"], n_seg["rodata"], n_seg["data"]))}

    if not quick:
        rep.head("3 flash the package (official 3.2-cn running)")
        a, b, c = menu_update(new, m0, n0)
        need((a, b) == (1, "finished"), "menu route: pre-check %s, result %s, %d flash writes, messages %s" % (a, b, len(c.ops), c.msgs))
        need(c.firm(0, len(m1)) == m1 and c.firm(ND1_LBA, len(n1)) == n1, "MAIN and ND1 in flash equal the package")
        need(not any("IPL" in s or "PTBL" in s for s in c.ops), "boot loader and partition table not written")
        flash_main = c.firm(0, len(m1))
        fired = []

        def once(kind, rel, n):
            if rel == 0x1000 and not fired:
                fired.append(1)
                return True
            return False
        a, b, c = menu_update(new, m0, n0, write_fail=once)
        need(b == -1 and bool(fired), "simulated write error at FIRM sector 0x1000: result %s" % b)
        a, b, c = menu_update(new, m0, n0, cam=c)
        if b == "finished" and bytes(c.ipl_raw) == rn[2][1] and c.firm(0, len(m1)) == m1:
            need(True, "second try in the same session repairs it")
        elif bytes(c.ipl_raw) != rn[2][1]:
            rep.note("a second try in the same session overwrites the boot loader block (every package with an IPL "
                     "record does this, the official one too): after a failed write do NOT start the update again "
                     "and do NOT remove the battery; follow section 8 of notes/boot_safety.md")
        else:
            need(False, "second try in the same session: result %s" % b)

        rep.head("4 boot loader on that flash content")
        bd = I.Board(flash_main, rn[3][1], verbose=False)
        res = bd.boot_now()
        need(res.startswith("jump to MAIN"), "IPL: " + res)
        for name, o, cl, end, size, va in SEG:
            need(bd.e.read_bytes(va, size) == ref[name], ".%s in memory equals the unpacked file" % name)
        need(bd.e.read_bytes(0, 0x44) == m1[:0x44], "vectors in memory")
        for s in bd.log:
            if s.startswith("decoder") and "STARVED" in s:
                need(False, s)

        rep.head("5 roll back to official 3.2-cn with the code of the new firmware")
        with CodeOf(ref):
            a, b, c = menu_update(off, m1, n1)
            need((a, b) == (1, "finished") and c.firm(0, len(m0)) == m0 and c.firm(ND1_LBA, len(n0)) == n0,
                 "menu route: pre-check %s, result %s, official MAIN and ND1 in flash" % (a, b))
            b, c = startup_update(off, m1, n1)
            need("success" in str(b) and c.firm(0, len(m0)) == m0 and c.firm(ND1_LBA, len(n0)) == n0,
                 "start-up route (locked card, \\FIRMWARE\\FIRMWARE.BIN): %s" % b)

    rep.head("6 software decoder for .data (suspend at switch-off)")
    e = _Base(override=ref)
    e.max_insn = 60_000_000
    o, cl, size = SEG[2][1], SEG[2][2], SEG[2][4]
    src, dst = e.alloc(cl + 0x400), e.alloc(size + 0x1000)
    e.write_bytes(src, m1[o:o + cl])
    n = e.call(0x323984, dst, src, cl)
    need(n - size in (0, 1) and e.read_bytes(dst, size) == ref["data"], "0x323984 gives %#x bytes, .data correct" % n)

    rep.head("7 ND1 at start-up")
    with CodeOf(ref):
        for tag, name in ((b"CHS", "Chinese"), (b"ENG", "English")):
            f = nd1_start(n1, tag)
            need(f[0] == 1 and f[1] == 1 and f[2] > 0, "%s: index ok %d, font loaded %d, %d glyphs, string 87 = %r" % ((name,) + f))
    need(sum(struct.unpack("<%dI" % (len(n1) // 4), n1)) - 2 * struct.unpack_from("<I", n1, 0x1FC)[0] & 0xFFFFFFFF == 0,
         "ND1 word sum at 0x1FC")
    a = struct.unpack_from("<H", n1, LANGS + 4)[0]
    wrong = []
    for i in range(12):
        st = struct.unpack_from("<I", n1, LANGS + 8 + 8 * i)[0]
        p = (a - 0x20 + st) * 512
        cnt = struct.unpack_from("<H", n1, p + 6)[0]
        s = sum(n1[p:p + 0x3FC]) + sum(n1[p + 0x400:p + 0x400 + cnt * 512]) & 0xFFFFFFFF
        if s != struct.unpack_from("<I", n1, p + 0x3FC)[0]:
            wrong.append(i)
    need(not wrong, "byte sums of the 12 language blocks %s" % (wrong or ""))

    rep.head("8 changed ranges")
    for name, o, cl, end, size, va in SEG:
        for lo, hi in ranges(o_seg[name][:size], ref[name]):
            (v, n, lev, why), = R.check([(va + lo, hi - lo)])
            line = "%s %#x..%#x %d bytes: %s %s" % (name, va + lo, va + hi, hi - lo, lev, why)
            if lev in ("USED", "MENU", "STARTUP"):
                need(False, line)
            elif lev != "free":
                rep.note(line)
            else:
                rep.head("  ok    " + line)
    r = ranges(n0, n1)
    rep.head("  nd1: %d ranges, %d bytes" % (len(r), sum(b - a for a, b in r)))
    return not rep.bad, rep


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    ok, rep = check(open(args[0], "rb").read(), quick="--quick" in sys.argv)
    print("RESULT %s, %d failed, %d notes" % ("OK" if ok else "NOT OK", len(rep.bad), len(rep.warn)))
    sys.exit(0 if ok else 1)
