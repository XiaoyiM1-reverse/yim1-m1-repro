#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""New menu labels for the resource record, laid out so that nothing lies in
memory that other functions of the firmware borrow.

The camera keeps the language block in RAM at 0x5DE4C400.  Two parts of that
buffer are also scratch memory of other functions:

    block offset 0x82000 .. 0x86800   index sector of ND1 and small tables
    block offset 0x8A000 .. 0xAA000   one flash block of saved settings

Officially only glyphs lie there; the small tables and the strings follow at
0xAA000.  nd1res.py packs everything towards the start when new glyphs do not
fit, which could put the strings or the new glyphs into those areas.  tidy()
therefore stores the last six entries at the end of the block again and lets
the glyph data step over the first area and end before the second one.

    python tools/labels.py FIRMWARE.bin ...      where things are in a file
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nd1res as R                                               # noqa: E402

FONT = os.environ.get("M1_FONT", "C:/Windows/Fonts/msyhl.ttc")
TAIL = range(66, 72)                       # inline images, string count and size, string table
BORROWED = ((0x82000, 0x86800), (0x8A000, 0xAA000))


def glyph_entry(recs, base):
    """-> (entry, size of its data part): offset table and records, no record in
    borrowed memory.  base: block offset of the entry."""
    off, table, body, seen = 4 * len(recs), [], bytearray(), {}
    for r in recs:
        if r not in seen:
            for lo, hi in BORROWED:
                p = base + off + len(body)
                if p < hi and p + len(r) > lo:
                    body += bytes(hi - p)
            seen[r] = off + len(body)
            body += r
        table.append(seen[r])
    return struct.pack("<%dI" % len(table), *table) + bytes(body), len(body)


def tidy(rec, code):
    """Same content, new places."""
    L = R.lang(rec, code)
    ents = R.contents(rec, L)
    recs = R._records(rec, L)
    total = L.size // R.SEC - 2
    starts = [None] * R.NENT
    pos = total
    for k in reversed(TAIL):
        pos -= R._up(len(ents[k]))
        starts[k] = pos
    seen, at = {}, 0
    for k in range(TAIL.start):
        if k == R.E_GLYPH:
            ents[k], size = glyph_entry(recs, 0x400 + at * R.SEC)
            ents[R.E_GSIZE] = struct.pack("<I", size)
        b = ents[k]
        if k in R.SHARED and b in seen:
            starts[k] = seen[b]
            continue
        if k in R.SHARED:
            seen[b] = at
        starts[k] = at
        at += R._up(len(b))
    if at > pos or starts[0] != 0 or 0x400 + at * R.SEC > BORROWED[1][0]:
        raise R.Nd1Error(code + ": 字库满了，放不下这么多新的字。请换成相机字库里已有的字，用 python tools/nd1res.py has %s 文字 检查" % code)
    head, body = bytearray(rec[L.off:L.off + 0x400]), bytearray(total * R.SEC)
    for k, b in enumerate(ents):
        struct.pack_into("<II", head, 8 + 8 * k, len(b), starts[k])
        body[starts[k] * R.SEC:starts[k] * R.SEC + len(b)] = b
    return R.fix_checksums(rec[:L.off] + bytes(head) + bytes(body) + rec[L.off + L.size:])


def put(rec, code, want, styles, font, again):
    """new letters and texts of one language; again: the layout has to be made anew in any case"""
    before = R._starts(rec, R.lang(rec, code))
    new = R.add_chars(rec, code, "".join(sorted(set("".join(want.values())))), styles, font)
    new = R.set_strings(new, code, want, styles=styles)
    return tidy(new, code) if again or R._starts(new, R.lang(new, code)) != before else new


def apply(rec, labels, styles, font=FONT):
    """labels: {language code or None for all others: {id: text}}; languages
    without an entry stay untouched."""
    if R.check(rec):
        raise R.Nd1Error("record: " + "; ".join(R.check(rec)))
    new = rec
    for L in R.languages(rec):
        want = labels.get(L.code, labels.get(None))
        if not want:
            continue
        try:
            new, short = put(new, L.code, want, styles, font, False), False
        except R.Nd1Error:                 # no room (3.2-f2, traditional Chinese): the official letters once more in a shorter coding, the pixels stay the same
            new, short = put(R.recompress(new, L.code), L.code, want, styles, font, True), True
        tables = lambda r: min(R.entry(r, R.lang(r, L.code), k).off for k in TAIL) - L.off
        if tables(new) < tables(rec) and any(tables(new) < hi and tables(rec) > lo for lo, hi in BORROWED):
            raise R.Nd1Error(L.code + ": 新的文字加起来太长了。一种语言的全部文字最多只能比官方的多大约 120 个字，再多的话，有的表格会移进别的程序借用的内存里，相机的菜单可能会乱。请缩短几条文字")
        # everything else must read back unchanged
        a, b = R.strings(rec, L.code), R.strings(new, L.code)
        if {i for i in a if a[i] != b[i]} - set(want) or any(b[i] != t for i, t in want.items()) or len(a) != len(b):
            raise R.Nd1Error(L.code + ": strings differ")
        fa, fb = R.fonts(rec, L.code), R.fonts(new, L.code)
        ga, gb = R._records(rec, L), R._records(new, R.lang(new, L.code))
        for s, m in fa.items():
            for c, i in m.items():
                a, b = ga[i], gb[fb[s][c]]
                if a != b and not (short and R.decode_glyph(a)[:3] == R.decode_glyph(b)[:3]):
                    raise R.Nd1Error("%s: style %d %s differs" % (L.code, s, c))
    if R.check(new) or len(new) != len(rec):
        raise R.Nd1Error("edited record is inconsistent")
    return new


def borrowed_glyphs(rec, L):
    """[(style, character)] of glyphs that lie in borrowed memory"""
    base = R.entry(rec, L, R.E_GLYPH).off
    out = []
    for s, m in R.fonts(rec, L).items():
        for c, i in m.items():
            p = base + R._u32(rec, base + 4 * i)
            n = rec[p + 1] << 8 | rec[p + 2]
            if any(p - L.off < hi and p - L.off + n > lo for lo, hi in BORROWED):
                out.append((s, c))
    return out


def report(rec):
    for L in R.languages(rec):
        g, t = R.entry(rec, L, R.E_GLYPH), R.entry(rec, L, R.E_STR)
        low = min(R.entry(rec, L, k).off for k in TAIL) - L.off
        print("  %s glyphs %#07x..%#07x  small tables from %#07x  strings %#07x..%#07x  end %#07x  glyphs in borrowed memory: %d" % (
            L.code, g.off - L.off, g.off - L.off + g.size, low, t.off - L.off, t.off - L.off + t.size, L.size,
            len(borrowed_glyphs(rec, L))))


if __name__ == "__main__":
    import m1codec as mc
    for p in sys.argv[1:] or ["official/firmware_3.2-cn.bin"]:
        print(p)
        report(bytes(mc.Firmware(open(p, "rb").read()).rec("ND1").body)[:R.SIZE])
