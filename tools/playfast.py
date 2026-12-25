#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Faster playback (notes/pb_show.md proposal A, notes/pb_list.md P1).

A   the view loads the 1440x1080 picture stored at the end of every M1 file; the big one is read for zoom only.
    88 words in the unused loader 0x793B4, four changed calls.  Anything unexpected: the official way.
P1  entering playback counts only the last folder again, not the whole card.

    playfast.py        prints the words"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import patch_small                                                # noqa: E402

WHAT = {0x793B4: "small picture first: finder and loader, in the place of an unused loader",
        0x796F4: "normal view: small picture first", 0x7A0D4: "info view: small picture first",
        0x79820: "picture type 2 (never requested) like type 0", 0x7B88C: "the same, second place",
        0x7647C: "entering playback: count the last folder only"}


def patches():
    """[(address, official bytes, new bytes, what)], neighbouring words joined"""
    w = sorted(patch_small.words() + [(0x7647C, 0xE3A00000, 0xE2670001)])
    out = []
    for a, old, new in w:
        o, n = struct.pack("<I", old), struct.pack("<I", new)
        if out and out[-1][0] + len(out[-1][1]) == a and out[-1][0] == 0x793B4:
            out[-1] = (out[-1][0], out[-1][1] + o, out[-1][2] + n, out[-1][3])
        else:
            out.append((a, o, n, WHAT[a]))
    return out


if __name__ == "__main__":
    for a, o, n, t in patches():
        print("%#x %4d bytes  %s -> %s  %s" % (a, len(o), o[:8].hex(), n[:8].hex(), t))
