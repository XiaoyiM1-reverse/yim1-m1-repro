#!/usr/bin/env python3
"""Who uses this?  Needs the tables of listing.py.
   xref.py lit VALUE [RANGE]   ldr-literal users of values in [VALUE, VALUE+RANGE]
   xref.py call TARGET          callers
   xref.py adr TARGET [RANGE]   pc-relative address users
   xref.py word VALUE [RANGE]   aligned words in rodata/data equal to VALUE..+RANGE"""
import os, sys, bisect
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m1img import Image, ROOT
N = os.path.join(ROOT, "listing")
k = sys.argv[1]; v = int(sys.argv[2], 16); rg = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0
if k == "word":
    import struct
    im = Image()
    for n, b, d in im.segs[2:]:
        for i in range(0, len(d) - 3, 4):
            x = struct.unpack_from("<I", d, i)[0]
            if v <= x <= v + rg: print(f"{n} {b+i:08x}: {x:08x}")
else:
    fn = {"lit": "lits.tsv", "call": "calls.tsv", "adr": "adrs.tsv"}[k]
    for l in open(os.path.join(N, fn)):
        p = l.rstrip("\n").split("\t")
        x = int(p[0], 16)
        if x < v: continue
        if x > v + rg: break
        print(" ".join(p))
