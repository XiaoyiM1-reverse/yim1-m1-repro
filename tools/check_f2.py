#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The program inside a finished 3.2-f2 file, byte for byte: official program + exactly the edits of the sources.
So everything tested on the sources is also true for the file.    check_f2.py [firmware.bin]"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_f2 as B                                              # noqa: E402
import build_film as BF                                           # noqa: E402
import m1codec as mc                                              # noqa: E402
import playfast                                                   # noqa: E402
import verify_fw                                                  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(B.ROOT, "build", "3_live", "firmware.bin")
new, off = mc.Firmware(open(path, "rb").read()), mc.Firmware(open(os.path.join(B.ROOT, "official", "firmware_3.2-cn.bin"), "rb").read())
blob, o = B.program()
edits = {"text": [(a, n) for _, a, n, _ in BF.films.patches()] + [(a, n) for a, _, n, _ in playfast.patches()], "rodata": [(B.AREA, blob)], "data": []}
for seg, a, _, n, _ in B.words(o):
    edits[seg].append((a, n))
for seg, a, _, n, _ in BF.SMALL:
    edits[seg].append((a, B.VERSION if a == 0x834674 else bytes.fromhex(n)))
bad = 0
for seg, va in (("text", 0x2000), ("rodata", 0x43F800), ("data", 0xC09B0000)):
    want, got = bytearray(verify_fw.unpack(off.stream(seg))[0]), verify_fw.unpack(new.stream(seg))[0]
    used = sorted((a, a + len(b)) for a, b in edits[seg])
    assert all(x[1] <= y[0] for x, y in zip(used, used[1:])), "two edits overlap"
    for a, b in edits[seg]:
        want[a - va:a - va + len(b)] = b
    diff = [i for i in range(len(want)) if want[i] != got[i]] if bytes(want) != got else []
    bad += bool(diff) or len(want) != len(got)
    print("%-7s %8d bytes, %2d edits (%d bytes): %s" % (seg, len(got), len(used), sum(b - a for a, b in used), "exactly as expected" if not diff else "DIFFERENT at %s" % [hex(va + i) for i in diff[:8]]))
print("RESULT", "FAILED" if bad else "OK")
sys.exit(bad)
