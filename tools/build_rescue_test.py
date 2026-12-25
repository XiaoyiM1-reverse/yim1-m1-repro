#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Card for testing the start-up update path without writing anything.

The file is the official 3.2-cn with one change: the SUM value in the MAIN
header is one too high.  The updater refuses it before the first flash write.
Every body stays official, so even a camera that ignored the sum would only
write the official firmware."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE]

d = bytearray(open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb").read())
m = re.search(rb"SUM=(\d+)", bytes(d[:256]))
new = str(int(m.group(1)) + 1).encode()
assert len(new) == len(m.group(1))
d[m.start(1):m.end(1)] = new
out = os.path.join(ROOT, "build", "0_rescue_test", "FIRMWARE.BIN")
os.makedirs(os.path.dirname(out), exist_ok=True)
open(out, "wb").write(d)
o = open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb").read()
print(out, len(d), "bytes that differ:", [hex(i) for i in range(len(d)) if d[i] != o[i]], m.group(1), "->", new)

import upd_startup as S                                          # noqa: E402
for title, kw in (("locked card, switch ON", {}), ("card not locked", {"card": 1}), ("battery 49", {"battery": (49, 0)}),
                  ("started with PLAYBACK", {"sub": 0xC})):
    r, texts, names, c = S.run(pkg=bytes(d), **kw)
    print("%-26s -> %s; flash writes %d" % (title, r, len(c.ops)), texts)
print("official file, locked card ->", S.run()[0], "; flash writes", len(S.run()[3].ops))
