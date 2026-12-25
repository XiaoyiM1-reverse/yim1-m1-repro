#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unpack official/firmware_3.2-cn.bin into img/, prove that the token codec is loss-less, and record
which token parameters the official streams use (work/token_stats.json)."""
import collections
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import m1codec as C  # noqa: E402

data = open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb").read()
if C.sha256(data) != C.OFFICIAL_SHA256:
    sys.exit("official/firmware_3.2-cn.bin is not the official 3.2-cn (other hash)")
fw = C.Firmware(data)
for r in fw.records:
    print(f"{r.rid:5s} len={len(r.body):8d} sum={r.sum_field} calc={r.calc_sum()} {'OK' if r.sum_field == r.calc_sum() else 'BAD'} | {r.line}")
assert fw.build() == data, "container round trip"
print("container round trip: identical")

img = os.path.join(ROOT, "img")
os.makedirs(img, exist_ok=True)
os.makedirs(os.path.join(ROOT, "work"), exist_ok=True)
main = fw.rec("MAIN").body
open(os.path.join(img, "vector_secinfo.bin"), "wb").write(main[:0x2000])
for rid in ("ND1", "IPL", "PTBL"):
    open(os.path.join(img, rid.lower() + ".bin"), "wb").write(fw.rec(rid).body)

stats = {}
for name, s in C.STREAMS.items():
    st = fw.stream(name)
    toks, tail = C.parse(st)
    assert C.serialise(toks, tail) == st, name
    out = C.decode(toks)
    lens = collections.Counter()
    dists = collections.Counter()
    overl = collections.Counter()
    pos = 0
    first_match = None
    maxd = 0
    mind = 1 << 30
    for i, t in enumerate(toks):
        if t >= 0x10000:
            sl, ln = C.match_fields(t)
            d = C.token_dist(t, pos)
            if first_match is None:
                first_match = (i, pos, d, ln)
            lens[ln] += 1
            maxd = max(maxd, d)
            mind = min(mind, d)
            dists[d] += 1
            if d < ln:
                overl[(d, ln)] += 1
            pos += ln
        else:
            pos += 1
    rest = main[s["off"] + s["clen"]:s["end"]]
    print(f"\n{name}: stream {len(st)} tokens {len(toks)} literals {sum(t < 0x10000 for t in toks)} -> {len(out)} bytes (table says {s['size']}), tail={tail}, last tokens={[hex(t) for t in toks[-10:]]}")
    print(f"   round trip identical; slack in slot = {len(rest)} bytes, all zero: {not any(rest)}")
    print(f"   distance {mind}..{maxd}; count d>4078: {sum(v for k, v in dists.items() if k > 4078)}; first match (idx,pos,dist,len)={first_match}")
    print(f"   lengths {dict(sorted(lens.items()))}")
    print(f"   overlapping matches {sum(overl.values())}, distinct (dist,len) {len(overl)}; dist=1: {sum(v for k, v in overl.items() if k[0] == 1)}")
    open(os.path.join(img, name + ".bin"), "wb").write(out[:s["size"]])
    stats[name] = dict(mind=mind, maxd=maxd, tokens=len(toks), out=len(out), slack=len(rest),
                       top_dists=sorted(dists)[-30:])
json.dump(stats, open(os.path.join(ROOT, "work", "token_stats.json"), "w"), indent=1)
