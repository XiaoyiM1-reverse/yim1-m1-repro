#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the firmware's own imaging set-up (0x3D7FA0) with and without the film
patch and compare every register write.

    python tests/test_film.py                      patch applied to the unpacked official program
    python tests/test_film.py build/2_film/firmware.bin   program unpacked from a finished file

Checked for every processing kind and a set of shooting states:
  * colour modes that are not film looks: the same writes, in the same order,
    with the same values as the official program
  * film looks: only the expected registers differ from Standard, and they hold
    the values computed independently from the look definition
  * r4-r11 and sp are restored, no memory outside stack, parameter blocks and
    registers is written that the official program does not write as well
  * the program never runs into the unused rest of the replaced code
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import film_code as F                                            # noqa: E402
import films                                                     # noqa: E402
from armemu import Emu                                           # noqa: E402
from m1img import Image                                          # noqa: E402

GEN = 0x3D7FA0
KINDS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18]
NO_LOOK = (0x15, 0x16, 0x17)     # the official program ignores the colour mode here, too
FILM = {0x18: "vivid", 0x27: "negative", 0x01: "chrome", 0x26: "silver"}
DEAD = [(F.F2 + 80, F.F2_END), (F.F4 + 228, F.F4_END), (F.F3 + 4, F.F3_END)]


def is_io(a):
    return 0x20000000 <= a < 0x40000000


def run(image, kind, mode, state=None):
    e = Emu(image)
    e.max_insn = 3_000_000
    ctx = e.alloc(0x200)
    e.w32(ctx + 0x70, 200)
    for off, v in (state or {}).items():
        e.w32(ctx + off, v)
    e.w32(ctx + 0x44, mode)
    e.hooks[0x240C00] = lambda em: True            # debug print
    keep = [0x40000000 + i for i in range(4, 12)]
    e.r[4:12] = keep
    io, mem, dead = [], set(), []
    low = [None]

    def lw(a, s, v, pc):
        if is_io(a):
            io.append((a, s, v))
        else:
            mem.add((a, s))
        low[0] = min(low[0] or e.r[13], e.r[13])

    e.log_w = lw
    for lo, hi in DEAD:
        for pc in range(lo, hi, 4):
            e.code_hooks[pc] = lambda em, pc=pc: dead.append(pc)
    sp = e.sp_top
    ret = e.call(GEN, kind, ctx)
    if e.r[4:12] != keep:
        raise AssertionError("r4-r11 not restored")
    out = {(a, s) for a, s in mem if not (low[0] - 0x100 <= a < sp + 0x100)}
    return io, out, dead, ret, e.icount


def expected(key):
    """register values of a look, from its definition only.  The addresses were
    found by poking single words of the parameter block."""
    look = films.LOOKS[key]
    want = {}
    s = [int(v) for v in films.slopes(look["curve"])]
    y = films.curve_points(s)
    base = 0x3011D5C0
    want[base] = 1 | y[0] << 16
    for i in range(1, 16, 2):                            # points 1..15, two per register
        want[base + 0x44 + 2 * (i - 1)] = y[i] | (y[i + 1] << 16 if i < 15 else 0)
    for i in range(0, 17, 2):
        want[base + 0x64 + 4 * (i // 2)] = s[i] | (s[i + 1] << 16 if i < 16 else 0)
    if key == "silver":                                  # matrix A: R(R,G,B) G(G,R,B) B(B,R,G); matrix B: zero
        r, g, b = look["weights"]
        k = 0x30115100
        want.update({k: r, k + 4: g | b << 16, k + 8: g, k + 0xC: r | b << 16, k + 0x10: b, k + 0x14: r | g << 16})
        want.update({k + 0x18 + 4 * i: 0 for i in range(6)})
        return want
    q = films.quantise(films.table(look))
    for i in range(24):
        l, c, h = (int(v) for v in q[i])
        if i < 16:
            a = 0x3011D0E0 + 4 * i
            want[a], want[a + 0x40], want[a + 0x80] = l * 4, c * 32, int(films.NODES[i]) + h * 32
        else:
            a = 0x3011D560 + 4 * (i - 16)
            want[a], want[a + 0x20], want[a + 0x40] = l * 4, c * 32, int(films.NODES[i]) + h * 32
    return want


def patched_image(path=None):
    if path:
        import m1codec as mc
        fw = mc.Firmware(open(path, "rb").read())
        import verify_fw
        segs = {n: bytes(verify_fw.unpack(fw.stream(n))[0][:len(Image().segs[k][2])]) for k, n in ((1, "text"), (2, "rodata"), (3, "data"))}
        return Image(segs)
    im = Image()
    segs = {n: bytearray(d) for n, _, d in im.segs}
    va = {n: v for n, v, _ in im.segs}
    for seg, a, b, _ in films.patches():
        segs[seg][a - va[seg]:a - va[seg] + len(b)] = b
    return Image({n: bytes(d) for n, d in segs.items()})


def bank(a):
    return a - 0x30000 if 0x30240000 <= a < 0x30248000 else a


def check_kind(job):
    kind, path = job
    import json
    d = json.load(open("data/shadowmap.json"))
    mp, names = ({int(k, 16): (int(v, 16) if n == "registers" else v) for k, v in d[n].items()} for n in ("registers", "blocks"))
    inv = {}
    for reg, sh in mp.items():
        inv.setdefault(sh, reg)
    reg = lambda a: inv.get(bank(a), bank(a))                    # noqa: E731
    off, new = Image(), patched_image(path)
    states = [{}, {0x70: 6400}, {0x13C: 1}, {0x13C: 2}, {0x50: 0x31}]
    states += [{0x10: 5, 0x14: v} for v in (0, 5, 8, 10, 13, 15, 17)] + [{0x10: 5, 0x14: 5, 0x13C: 1}]
    text, changed, bad, n = [], {}, 0, 0
    for st in (states if kind in (0, 1, 3, 0xC, 0xF) else states[:1]):
        try:
            std_io, std_mem, _, _, std_n = run(off, kind, 0, st)
        except Exception as x:                                   # kind not supported by the official program
            try:
                run(new, kind, 0, st)
                bad += 1
                text.append("kind %#x: official fails (%s) but patched does not" % (kind, x))
            except Exception as y:
                if str(y) != str(x):
                    bad += 1
                    text.append("kind %#x: different failure: %s / %s" % (kind, x, y))
            continue
        std = {a: v for a, _, v in std_io}
        same = (0, 2, 0x10, 0x17, 0x19, 0x25, 0x28, 0x3F, 0x100, 0xFFFFFFFF) if not st else (0,)
        if kind in NO_LOOK:
            same += tuple(FILM)
        for m in same:
            a, b = run(off, kind, m, st), run(new, kind, m, st)
            n += 1
            if a[:2] != b[:2] or a[3] != b[3] or b[2]:
                bad += 1
                text.append("kind %#x mode %#x state %s: not identical to the official program" % (kind, m, st))
        for m, key in FILM.items() if kind not in NO_LOOK else ():
            io, mem, dead, ret, cnt = run(new, kind, m, st)
            o_io, o_mem, _, o_ret, o_cnt = run(off, kind, m, st)
            n += 1
            got = {a: v for a, _, v in io}
            err = []
            if [x[:2] for x in io] != [x[:2] for x in o_io]:
                err.append("different register sequence")
            if mem - o_mem - std_mem:
                err.append("extra memory writes %s" % sorted(hex(x[0]) for x in mem - o_mem - std_mem)[:5])
            if dead:
                err.append("runs into unused code at %#x" % dead[0])
            if ret != o_ret:
                err.append("return value")
            byreg = {}
            for a, v in got.items():
                byreg.setdefault(reg(a), set()).add(v)
            want = {inv.get(mp.get(k), k): v for k, v in expected(key).items()}    # same names as reg()
            if st.get(0x10) == 5 and st[0x14] in (5, 8, 10):     # the official contrast levels win over any look
                want = {k: v for k, v in want.items() if not 0x3011D5C0 <= k < 0x3011D64C}
            miss = {hex(k): (hex(v), [hex(x) for x in byreg.get(k, ())]) for k, v in want.items() if byreg.get(k) != {v}}
            if miss:
                err.append("%d wrong values %s" % (len(miss), dict(list(miss.items())[:4])))
            diff = {reg(a) for a in got if got[a] != std.get(a)}
            changed.setdefault(key, set()).update(diff)
            if err:
                bad += 1
                text.append("kind %#x mode %#x state %s: %s" % (kind, m, st, "; ".join(err)))
            if kind == 1 and not st:
                text.append("kind 1 %-9s %3d registers differ from Standard, %d instructions (official mode %d, Standard %d)"
                            % (key, len(diff), cnt, o_cnt, std_n))
    return text, changed, bad, n, names


def main():
    from concurrent.futures import ProcessPoolExecutor
    path = sys.argv[1] if len(sys.argv) > 1 else None
    changed, bad, n = {}, 0, 0
    with ProcessPoolExecutor(int(os.environ.get("M1_POOL", 0)) or min(12, os.cpu_count() or 4)) as ex:
        for text, ch, b, k, names in ex.map(check_kind, [(k, path) for k in KINDS]):
            for t in text:
                print(t)
            bad, n = bad + b, n + k
            for key, r in ch.items():
                changed.setdefault(key, set()).update(r)
    for key, r in changed.items():
        groups = {}
        for a in sorted(r):
            groups.setdefault(names.get(a, "?").rstrip("0123456789"), []).append(a)
        print(key, "registers that ever differ from Standard:",
              ", ".join("%s %08x-%08x (%d)" % (k, min(v), max(v), len(v)) for k, v in groups.items()))
    print("%d comparisons, %d problems" % (n, bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
