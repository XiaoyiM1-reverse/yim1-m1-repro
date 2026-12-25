#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Text-only test firmware: official 3.2-cn with three renamed colour modes in
Simplified Chinese.  Only the ND1 (resource) record changes; the main program,
boot loader and partition table stay byte-identical to the official file.

  build_text.py  ->  build/1_text_test/firmware.bin
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import labels                                                    # noqa: E402
import m1codec as mc                                             # noqa: E402
import nd1res as R                                               # noqa: E402

LABELS = {100: "鲜艳胶片", 101: "黑白胶片", 102: "高反差胶片"}


def main():
    with open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb") as f:
        raw = f.read()
    if mc.sha256(raw) != mc.OFFICIAL_SHA256:
        sys.exit("the official file has the wrong hash")
    fw = mc.Firmware(raw)
    nd1 = bytes(fw.rec("ND1").body)
    pad = nd1[R.SIZE:] if len(nd1) > R.SIZE else b""
    rec = nd1[:R.SIZE]
    new = labels.apply(rec, {"CHS": LABELS}, [1, 2, 3])
    fw.rec("ND1").body[:] = new + pad
    out = os.path.join(ROOT, "build", "1_text_test")
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "firmware.bin")
    data = fw.build()
    with open(path, "wb") as f:
        f.write(data)
    print(path, len(data), mc.sha256(data))


if __name__ == "__main__":
    main()
