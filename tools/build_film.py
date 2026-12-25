#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Film firmware: official 3.2-cn plus four film looks in the colour-mode menu.

  place on the page   official      new label    look (films.py)   stored value, internal mode
  1                   标准          标准         unchanged         0  0x00
  2                   人像          经典负片     negative          2  0x27
  3                   鲜艳          艳丽正片     vivid             1  0x18
  4                   黑白          经典正片     chrome            3  0x01
  5                   高反差黑白    银盐黑白     silver            4  0x26

The black and white look has to stay in the last place: one of the built-in
templates asks for the mode "HighContrastBW".

What changes
  MAIN .text    colour set-up code and film records (film_code.py), inside the
                space of the code they replace; the text id of the 人像 button
                (its official text is shared with the scene menu)
  MAIN .rodata  picture table entry 1, used by the fourth button only: it now
                points to picture 0, an unused colour landscape that is already
                in the firmware; two letters of the version text on the
                firmware page, 3.2-cn -> 3.2-f1
  ND1           the labels in all languages, new Chinese characters
  IPL, PTBL, .data, .secinfo and all headers except SUM= stay as they are.

  build_film.py [OUTPUT]     default: build/2_film/firmware.bin
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import films                                                     # noqa: E402
import labels                                                    # noqa: E402
import m1codec as mc                                             # noqa: E402
import m1patch as mp                                             # noqa: E402
import nd1res as R                                               # noqa: E402

VIVID, NEG, CHROME, SILVER = 100, 133, 101, 102   # 133 "滤镜" has no user in the firmware
OFFICIAL_133 = {"ENG": "Filter", "CHS": "滤镜"}
LABELS = {
    "CHS": {VIVID: "艳丽正片", NEG: "经典负片", SILVER: "银盐黑白", CHROME: "经典正片"},
    "CHT": {VIVID: "艷麗正片", NEG: "經典負片", SILVER: "銀鹽黑白", CHROME: "經典正片"},
    None: {VIVID: "Vivid Slide", NEG: "Classic Neg", SILVER: "Silver B&W", CHROME: "Classic Slide"},
}
STYLES = [1, 2, 3]

# (segment, va, official bytes, new bytes, what)
SMALL = [
    ("text", 0x169290, "6330a0e3", "8530a0e3", "人像 button: text id 0x63 -> 0x85"),
    ("rodata", 0x6B926C, "5c006c001e240000", "f4926b00676d0000", "sample picture of the fourth button"),
    ("rodata", 0x834674, "332e322d636e00", "332e322d663100", "version text on the firmware page"),
]


def resource(rec):
    for code, text in OFFICIAL_133.items():
        if R.strings(rec, code)[NEG] != text:
            sys.exit("string 133 is not the expected one in " + code)
    return labels.apply(rec, LABELS, STYLES)


def main():
    with open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb") as f:
        raw = f.read()
    if mc.sha256(raw) != mc.OFFICIAL_SHA256:
        sys.exit("the official file has the wrong hash")
    fw = mc.Firmware(raw)

    nd1 = bytes(fw.rec("ND1").body)
    fw.rec("ND1").body[:] = resource(nd1[:R.SIZE]) + nd1[R.SIZE:]

    edits = {"text": [], "rodata": []}
    for seg, va, b, what in films.patches():
        edits[seg].append((va, b, what))
    for seg, va, old, new, what in SMALL:
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        edits[seg].append((va, new, what))
    main_rec = fw.rec("MAIN")
    for seg, items in edits.items():
        st = mp.Stream(seg, fw.stream(seg))
        for s, va, old, new, what in SMALL:
            if s == seg and bytes(st.raw[va - st.va:va - st.va + len(old) // 2]) != bytes.fromhex(old):
                sys.exit("unexpected official bytes at %#x" % va)
        blob, reports = mp.patch(st, [(va - st.va, b) for va, b, _ in items])
        p = mc.STREAMS[seg]
        assert len(blob) == p["clen"]
        main_rec.body[p["off"]:p["off"] + p["clen"]] = blob
        for va, b, what in sorted(items):
            print("%-7s %#x  %3d bytes  %s" % (seg, va, len(b), what))
        for r in reports:
            print("    %s: packed again, %s" % (seg, r["note"]))

    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "2_film", "firmware.bin")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = fw.build()
    with open(path, "wb") as f:
        f.write(data)
    print(path, len(data), mc.sha256(data))


if __name__ == "__main__":
    main()
