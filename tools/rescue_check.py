#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tell whether an edit of .text/.rodata/.data touches something that the camera needs before or during an official
re-flash.  Data: data/rescue_set.json (addresses that the official update code used
when it ran in the emulator, and what direct calls reach from there; see notes/boot_safety.md).

usage: rescue_check.py VA:LEN [VA:LEN ...]        (hex, no 0x)
   or: from rescue_check import check; check([(va, length), ...]) -> list of (va, length, level, reason)

level  USED      executed / read when the update path was emulated: do not change
       MENU      the update page of the menu, its key handler and jobs, or a function they call directly
       STARTUP   reachable by direct calls from the start-up steps that run before the rescue decision at 0x206C4
       REACHABLE reachable by direct calls from file, card, text output, battery and screen functions of that path
       free      none of these.  This is no proof: function pointers and messages to other tasks are not followed.
Literal test for data: an address that such code loads lies inside the edit, or up to 0x400 bytes below it."""
import bisect
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SET = json.load(open(os.path.join(HERE, "..", "data", "rescue_set.json")))


def _hit(ranges, lo, hi):
    for a, b in ranges:
        if a < hi and lo < b:
            return a, b
    return None


def _lit(lits, lo, hi, back=0x400):
    i = bisect.bisect_left(lits, lo - back)
    out = []
    while i < len(lits) and lits[i] < hi:
        out.append(lits[i])
        i += 1
    return out


def check(edits):
    res = []
    for va, n in edits:
        lo, hi = va, va + n
        if va < 0x2000 or 0x43F438 <= va < 0x43F800:
            res.append((va, n, "USED", "vectors / .secinfo / gap between sections"))
        elif va < 0x43F438:
            for key, lev in (("text_dynamic", "USED"), ("text_menu", "MENU"), ("text_startup", "STARTUP"),
                             ("text_static", "REACHABLE")):
                h = _hit(SET[key], lo, hi)
                if h:
                    res.append((va, n, lev, "function range %#x..%#x" % h))
                    break
            else:
                res.append((va, n, "free", ""))
        else:
            h = _hit(SET["data_read"], lo, hi)
            if h:
                res.append((va, n, "USED", "bytes %#x..%#x are read" % h))
                continue
            for key, lev in (("data_literals_dynamic", "USED"), ("data_literals_menu", "MENU"),
                             ("data_literals_startup", "STARTUP"), ("data_literals_static", "REACHABLE")):
                l = _lit(SET[key], lo, hi)
                if l:
                    inside = [x for x in l if x >= lo]
                    res.append((va, n, lev if inside else lev + "?", "address loaded by that code: %s%s" % (
                        ", ".join("%#x" % x for x in (inside or l)[-4:]), "" if inside else " (below the edit, size unknown)")))
                    break
            else:
                res.append((va, n, "free", ""))
    return res


if __name__ == "__main__":
    ed = []
    for a in sys.argv[1:]:
        v, _, l = a.partition(":")
        ed.append((int(v, 16), int(l or "4", 16)))
    for va, n, lev, why in check(ed):
        print("%#010x +%#x  %-10s %s" % (va, n, lev, why))
