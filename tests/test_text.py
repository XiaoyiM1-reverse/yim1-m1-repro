#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Text test of a finished firmware file with the camera's own code.

    python tests/test_text.py FIRMWARE.bin

For all twelve languages: the firmware's loader accepts the block; then the
borrowed parts of the buffer (see labels.py) are filled with garbage and every
string and every glyph of the edited languages is read back through the
firmware's own look-up functions and compared with the official record.

Letters that labels.py had to code again in a shorter way (only when a font was
full) must have the same pixels, and the camera's own drawing code has to make
the same picture of them as of the official ones."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import fw_load as F                                              # noqa: E402
import labels                                                    # noqa: E402
import m1codec as mc                                             # noqa: E402
import nd1res as R                                               # noqa: E402

RAM = 0x5DE4C400


def drawn(rec, code, todo):
    """pictures of the letters [(style, letter)], twelve at a time, made by the camera's drawing function 14D6D0"""
    import render
    e, out = render.boot(code, rec), []
    e.hooks[0x2EB70] = lambda m: (m.r.__setitem__(0, text), True)[1]         # the camera asks for text number 1 and gets ours
    for s in sorted({a for a, _ in todo}):
        t = "".join(c for a, c in todo if a == s)
        for k in range(0, len(t), 12):
            text, box = e.alloc(64), e.alloc(64)
            e.write_bytes(text, t[k:k + 12].encode("utf-16-be") + b"\0\0")
            e.write_bytes(box, bytes(64))
            e.w32(box + 4, 1)
            e.w32(box + 0x18, s)
            render.clear(e)
            blank = [e.read_bytes(a, 720 * 480) for a in render.planes(e).values()]
            e.call(0x14D6D0, 3, 10, 200, 700, 80, box)
            out.append([e.read_bytes(a, 720 * 480) for a in render.planes(e).values()])
            assert out[-1] != blank, "nothing drawn"
    return out


def one(job):
    path, code = job
    rec = bytes(mc.Firmware(open(path, "rb").read()).rec("ND1").body)[:R.SIZE]
    off = R.load()
    e, lid, ok = F.boot(rec, code)
    if ok != 1:
        return code, ["loader refuses the block"], 0, 0
    L, bad = R.lang(rec, code), []
    borrowed = not labels.borrowed_glyphs(rec, L) and L.size > labels.BORROWED[0][0]
    if borrowed:
        for lo, hi in labels.BORROWED:
            hi = min(hi, min(R.entry(rec, L, k).off for k in labels.TAIL) - L.off)
            e.write_bytes(RAM + lo, b"\xA5" * (hi - lo))
    want, old = R.strings(rec, code), R.strings(off, code)
    n = 0
    for i, t in want.items():
        got = F.text(e, i)
        n += 1
        if got != t:
            bad.append("string %d reads %r instead of %r" % (i, got, t))
    changed = {i: (old[i], want[i]) for i in want if old[i] != want[i]}
    g, short = 0, []
    fo = R.fonts(off, code)
    for s, m in R.fonts(rec, code).items():
        t = e.call(0x2EB30, s)
        count = e.call(0x2EB38)
        codes = {}
        for i in range(count):
            codes.setdefault(e.r32(t + 4 * i), i)
        for c in m:
            if ord(c) < 0x100 and ord(c) not in codes:
                continue                                          # reached through the 8-bit map
            i = codes.get(ord(c))
            if i is None:
                bad.append("style %d %s not found" % (s, c))
                continue
            p = e.call(0x2EB40, i)
            n_ = e.r8(p + 1) << 8 | e.r8(p + 2)
            ram = e.read_bytes(p, n_)
            g += 1
            ref = (off, fo[s][c]) if c in fo.get(s, {}) else (rec, m[c])
            base = R.entry(ref[0], R.lang(ref[0], code), R.E_GLYPH).off
            q = base + R._u32(ref[0], base + 4 * ref[1])
            if n_ and ram != ref[0][q:q + n_] and ref[0] is off and R.decode_glyph(ram)[:3] == R.decode_glyph(off[q:q + 4096])[:3]:
                short.append((s, c))
            elif ram != ref[0][q:q + n_] or not n_:
                bad.append("style %d %s: glyph damaged" % (s, c))
    if short and drawn(rec, code, short) != drawn(off, code, short):
        bad.append("%d letters in a shorter coding are drawn differently" % len(short))
    elif short:
        changed["shorter coding"] = ("%d letters coded again" % len(short), "the camera's code draws them the same")
    return code, bad, n, g, changed, borrowed


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    path, fail = sys.argv[1], 0
    with ProcessPoolExecutor(int(os.environ.get("M1_POOL", 0)) or 6) as ex:
        for r in ex.map(one, [(path, L.code) for L in R.languages(R.load())]):
            code, bad = r[0], r[1]
            fail += len(bad)
            print("%s: %d strings, %d glyphs, %d problems%s  %s" % (code, r[2], r[3], len(bad), "  (borrowed memory overwritten first)" if len(r) > 5 and r[5] else "",
                                                                  "; ".join("%s->%s" % v for v in r[4].values()) if len(r) > 4 else ""))
            for b in bad[:5]:
                print("    " + b)
    print("RESULT " + ("OK" if not fail else "FAILED"))
    sys.exit(1 if fail else 0)
