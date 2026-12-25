#!/usr/bin/env python3
"""Print a piece of the official program from listing/text.lst (made by listing.py).

    python tools/show.py ADDRESS [LINES]        address in hex, default 60 lines
    python tools/show.py find TEXT              lines of the listing that contain TEXT (first 60)

Known names from data/names.txt are added behind calls."""
import bisect, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def names():
    d = {}
    for l in open(os.path.join(ROOT, "data", "names.txt"), encoding="utf-8"):
        l = l.split("#")[0].split(None, 1)
        if len(l) == 2:
            d[int(l[0], 16)] = l[1].strip()
    return d


def main():
    p = os.path.join(ROOT, "listing", "text.lst")
    if not os.path.exists(p):
        sys.exit("listing/text.lst is missing: run  python tools/listing.py  first (about half a minute)")
    lines = open(p, encoding="utf-8").read().split("\n")
    if sys.argv[1] == "find":
        for l in [l for l in lines if sys.argv[2] in l][:60]:
            print(l)
        return
    n, know = int(sys.argv[2]) if len(sys.argv) > 2 else 60, names()
    va = "%08x" % (int(sys.argv[1], 16) & ~3)
    rows = [i for i, l in enumerate(lines) if l[8:10] == "  "]
    i = rows[bisect.bisect_left(rows, va, key=lambda k: lines[k][:8])]
    for l in lines[max(0, i - 1):i + n]:
        m = re.search(r"\bbl?\w* +#0x([0-9a-f]+)$", l)
        print(l + ("   ; <%s>" % know[int(m[1], 16)] if m and int(m[1], 16) in know else ""))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main()
