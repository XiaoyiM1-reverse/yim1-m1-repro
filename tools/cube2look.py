#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Turn a .cube file (made for finished Standard pictures, sRGB-like values in and out) into a look of the YI M1.

    python tools/cube2look.py FILE.cube OUT.json [--front] [--pictures A.jpg B.jpg ...]
    (comparison picture: lut_sheet.py; test in the emulator: tests/t_regs.py after look_data.py and build_module.py)

Variant A: 24 nodes of the colour equaliser + 17 slopes of the luma curve = 89 bytes, the record of tools/film_code.py.
Variant B (--front): the same record, 9 numbers for the chroma matrix (RGBLMAT B, it can tint the greys) and an own main gamma table,
given as 17 slopes on the output of the official table (a contrast curve on R, G, B, which is what most LUTs contain).

What it does: takes colours that occur in pictures (skin, sky, foliage, reds, greys, the camera's own sample photos, a coarse grid),
asks the LUT what should become of them, and looks for the settings whose picture comes closest (CIE94-like colour difference,
Levenberg-Marquardt).  The search is about changes RELATIVE to the official Standard table, because the LUT expects a Standard picture;
only these changes are kept smooth.  The unknown detail of the hardware (how the luma factor fades towards grey) is handled by asking
for a result that is good with every version of it (colour_model.FADES).  Then the values are rounded to firmware units and polished there."""
import argparse
import io
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import colour_model as M                                                      # noqa: E402
from colour_model import DEG, NODES, STD, Look, lut, films                           # noqa: E402

HUE = 32 * 360 / 65536                                                        # one unit of the hue byte in degrees
END = 4095 / 128                                                              # s0 + 2 (s1 .. s15) + s16
IN_FADES = ("06", "15", "25", "25open")                                             # versions of the fade used in the fit
OUT_H = DEG + STD[:, 2]                                                       # hue of the nodes in the finished Standard picture

# typical colours, sRGB 8 bit: (weight of the class, spread, colours)
CLASSES = {
    "skin": (1.0, .035, [(255, 219, 192), (241, 194, 160), (224, 172, 135), (204, 152, 130), (198, 134, 100), (165, 111, 82), (141, 85, 62),
                         (115, 82, 68), (92, 58, 44), (232, 184, 170), (214, 160, 138), (176, 124, 98)]),
    "sky": (.7, .03, [(110, 160, 215), (135, 180, 225), (90, 135, 195), (165, 200, 232), (70, 115, 180), (190, 212, 232), (98, 122, 157), (60, 100, 165),
                      (150, 185, 215)]),
    "foliage": (.7, .035, [(87, 108, 67), (60, 85, 40), (120, 135, 60), (95, 125, 70), (140, 160, 90), (70, 100, 60), (45, 65, 35), (110, 130, 85),
                           (160, 175, 110), (85, 105, 45)]),
    "red": (.6, .035, [(175, 54, 60), (200, 30, 40), (150, 25, 30), (215, 60, 50), (120, 20, 28), (230, 80, 70), (190, 45, 30), (95, 20, 22)]),
    "warm": (.4, .03, [(214, 126, 44), (231, 199, 31), (224, 163, 46), (190, 120, 70), (150, 100, 60), (235, 210, 150), (120, 85, 55), (200, 170, 120)]),
    "blue": (.35, .03, [(56, 61, 150), (30, 50, 120), (40, 80, 170), (80, 91, 166), (94, 60, 108), (187, 86, 149), (8, 133, 161), (103, 189, 170)]),
}
GREY_WEIGHT, PICTURE_WEIGHT, GRID_WEIGHT = .8, 2.2, .35


def picture_colours(a, n, rng):
    a = a.reshape(-1, 3)
    return a[rng.permutation(len(a))[:n]]


def samples(pictures=(), seed=5, per_class=150, per_picture=170):
    """-> colours, weights, class names; the pictures are the camera's sample photos (from the firmware) and what the caller adds"""
    from PIL import Image
    import mock_camera
    rng = np.random.default_rng(seed)
    col, wt, tag = [], [], []

    def add(c, w, t):
        c = np.clip(c, 0, 1)
        col.append(c)
        wt.append(np.full(len(c), w / len(c)))
        tag.extend([t] * len(c))
    for name, (w, spread, rgb) in CLASSES.items():
        b = np.array(rgb, float)[rng.integers(0, len(rgb), per_class)] / 255
        add(b * rng.uniform(.75, 1.15, (per_class, 1)) + rng.normal(0, spread, (per_class, 3)), w, name)
    small = lambda im: np.asarray(im.convert("RGB").resize((120, 80), Image.LANCZOS), float) / 255      # noqa: E731
    ims = [small(Image.open(io.BytesIO(b))) for b in mock_camera.TEMPLATES] + [small(Image.open(p)) for p in pictures]
    for a in ims:
        c = picture_colours(a, per_picture, rng)
        add(c * rng.uniform(.6, 1.12, (len(c), 1)), PICTURE_WEIGHT / len(ims), "picture")
    add(np.repeat(np.linspace(0, 1, 65)[:, None], 3, 1), GREY_WEIGHT, "grey")
    g = np.linspace(.06, .94, 6)
    add(np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3), GRID_WEIGHT, "grid")
    return np.concatenate(col), np.concatenate(wt), np.array(tag)


# ------------------------------------------------------------------ distance
def frame(want):
    """for CIE94-like residuals: scale of lightness, chroma, hue and the direction of the chroma at the wanted colours"""
    c = np.hypot(want[:, 1], want[:, 2])
    u = np.where(c[:, None] > 1e-6, want[:, 1:] / np.maximum(c, 1e-6)[:, None], [1., 0.])
    sl = 1 + .015 * (want[:, 0] - 50) ** 2 / np.sqrt(20 + (want[:, 0] - 50) ** 2)
    return u, sl, 1 + .045 * c, 1 + .015 * c


def residual(got, want, fr):
    u, sl, sc, sh = fr
    d = got - want
    r = np.stack([d[:, 0] / sl, (d[:, 1] * u[:, 0] + d[:, 2] * u[:, 1]) / sc, (d[:, 2] * u[:, 0] - d[:, 1] * u[:, 1]) / sh], -1)
    return r / np.sqrt(1 + (r * r).sum(-1, keepdims=True) / 144)               # single colours out of reach do not decide


# ------------------------------------------------------------------ parameters
class Shape:
    """vector <-> Look.  Order: 24 x (luma, chroma, turn / 60) relative to Standard, 17 slopes, then matrix B, matrix A, 17 slopes of a
    tone curve on the gamma table if asked for"""

    def __init__(self, B=False, A=False, tone=False, luma=True):
        self.B, self.A, self.tone, self.luma = B, A, tone, luma

    def start(self, slopes):
        v = [np.tile([1., 1., 0.], 24), slopes]
        if self.B:
            v.append(np.zeros(9))
        if self.A:
            v.append(np.zeros(9))
        if self.tone:
            v.append(np.ones(17) * END / 32)
        return np.concatenate(v)

    def look(self, v):
        r = v[:72].reshape(24, 3)
        k = Look(np.stack([STD[:, 0] * r[:, 0], STD[:, 1] * r[:, 1], STD[:, 2] + 60 * r[:, 2]], 1), v[72:89])
        i = 89
        if self.B:
            k.B = M.B0 + 512 * v[i:i + 9].reshape(3, 3)
            i += 9
        if self.A:
            k.A = M.A0 + 512 * v[i:i + 9].reshape(3, 3)
            i += 9
        if self.tone:
            x = np.linspace(0, 1, 257)
            k.tone = (x, M.curve(v[i:i + 17], x))
        return k

    def limits(self, v):
        v = v.copy()
        r = v[:72].reshape(24, 3)
        lo = [.70 if self.luma else 1, .3, None]
        r[:, 0] = np.clip(r[:, 0], lo[0], 1.30 if self.luma else 1)
        r[:, 1] = np.clip(r[:, 1], .25, CHROMA_MAX / STD[:, 1])
        t = np.clip(STD[:, 2] + 60 * r[:, 2], -HUE_MAX, HUE_MAX)
        t = np.clip(t, 1.0 - DEG, 359.0 - DEG)                                # the targets must stay inside 0..65535
        r[:, 2] = (t - STD[:, 2]) / 60
        v[72:89] = np.clip(v[72:89], .05, 1.98)
        if self.tone:
            v[-17:] = np.clip(v[-17:], .05, 3)
        return v

    def penalty(self, v):
        r = v[:72].reshape(24, 3) * [1, 1, 1]
        gap = np.diff(np.concatenate([OUT_H, [OUT_H[0] + 360]]))
        n = (r - [1, 1, 0]) * SMOOTH
        d = (np.roll(n, -1, 0) - n) / gap[:, None]                            # slope between neighbours
        c = (d - np.roll(d, 1, 0)) / np.sqrt((gap + np.roll(gap, 1)) / 2)[:, None]
        out = [c.ravel() * 60, d.ravel() * np.repeat(np.sqrt(gap), 3) * 1.2, (n * KEEP).ravel()]
        # amplification of colour noise across the hue: chroma factor x stretch of the hue
        t = DEG + STD[:, 2] + 60 * r[:, 2]
        g0 = np.diff(np.concatenate([DEG, [DEG[0] + 360]]))
        st = np.diff(np.concatenate([t, [t[0] + 360]])) / g0
        ch = STD[:, 1] * r[:, 1]
        amp = (ch + np.roll(ch, -1)) / 2 * st
        w = np.sqrt(np.minimum(g0, 12) / 12)
        out += [np.maximum(amp - 2.2, 0) * w * 1.5, np.maximum(.45 - st, 0) * w * 4, np.maximum(ch - 1.45, 0) * 1.5]
        s = v[72:89]
        out += [np.diff(s, 2) * CURVE, np.diff(s, 3) * CURVE / 2, [(s[0] + 2 * s[1:16].sum() + s[16] - END) * 40]]
        i = 89
        if self.B:
            m = v[i:i + 9].reshape(3, 3)
            out += [m.ravel() * MATRIX, m.sum(1) * 1.0]
            i += 9
        if self.A:
            m = v[i:i + 9].reshape(3, 3)
            out += [m.ravel() * 1.2, m.sum(1) * 400]                          # white must stay white
            i += 9
        if self.tone:
            s = v[i:i + 17]
            out += [np.diff(s, 2) * CURVE, [(s[0] + 2 * s[1:16].sum() + s[16] - END) * 40]]
        return np.concatenate([np.ravel(x) for x in out])


CHROMA_MAX, HUE_MAX = 1.6, 127 * HUE
SMOOTH, KEEP = np.array([8., 1.5, 2.2]), np.array([1., .03, .03])       # luma factor, chroma factor, turn; the luma factor is the least certain one


class Problem:
    def __init__(self, target, c, w, shape, fades=IN_FADES):
        self.shape, self.want = shape, M.to_lab(np.clip(target(c), 0, 1))
        self.fr, self.sw, self.fades = frame(self.want), np.sqrt(w / w.sum() / len(fades))[:, None], fades
        self.base = [M.undo_standard(c, f) for f in fades]
        self.x = [M.camera_rgb(*b)[0] for b in self.base] if shape.A or shape.B or shape.tone else None

    def cost(self, v):
        k, r = self.shape.look(v), []
        for i, f in enumerate(self.fades):
            b = self.base[i]
            if self.x is not None:
                y, cb, cr = M.ycc_in(self.x[i], k.A, k.B, k.tone)
                b = y, np.hypot(cb, cr), np.degrees(np.arctan2(cr, cb)) % 360
            r.append((residual(M.to_lab(k.finish(*b, f)), self.want, self.fr) * self.sw).ravel())
            r.append(EDGE * np.minimum(k.over, .15) * self.sw[:, 0])          # keep drawing in strong reds, oranges, blues
        self.parts = sum(float(x @ x) for x in r)
        return np.concatenate(r + [self.shape.penalty(v) * PENALTY])


PENALTY, CURVE, EDGE, MATRIX = .2, 3., 40., 15.


def solve(p, v, steps=25, say=False):
    lim = p.shape.limits
    v, mu = lim(v), 1e-2
    r = p.cost(v)
    e = r @ r
    for it in range(steps):
        J = np.empty((len(r), len(v)))
        for j in range(len(v)):
            q = v.copy()
            q[j] += 1e-3
            J[:, j] = (p.cost(q) - r) / 1e-3
        H, b = J.T @ J, J.T @ r
        for _ in range(8):
            q = lim(v - np.linalg.solve(H + mu * np.diag(np.diag(H) + 1e-7), b))
            rq = p.cost(q)
            if rq @ rq < e:
                break
            mu *= 5
        else:
            break
        gain, v, r, e, mu = e - rq @ rq, q, rq, rq @ rq, max(mu / 6, 1e-6)
        if say:
            print("   step %2d cost %.5f" % (it, e))
        if gain < 3e-5 * e:
            break
    return v, e


def grey_start(target):
    y = np.linspace(0, 1, 257)
    g = np.maximum.accumulate(np.clip(target(np.repeat(y[:, None], 3, 1)) @ [.299, .587, .114], 0, 1))
    p = np.interp(np.arange(17) / 16, y, g)
    p = (p - p[0]) / (p[-1] - p[0])
    S = np.zeros((16, 17))
    for i in range(16):
        S[i, :i + 1] += 1
        S[i, 1:i + 2] += 1
    D = np.diff(np.eye(17), 2, 0) * 1.0
    s = np.linalg.lstsq(np.vstack([S[:15], S[15:] * 100, D]), np.concatenate([p[1:16] * END, [END * 100], np.zeros(15)]), rcond=None)[0]
    return np.clip(s, .05, 1.98)


# ------------------------------------------------------------------ firmware units
def to_units(k):
    """Look -> nodes (24 x luma u8, chroma u8, hue s8), slopes (17 x u8) whose sum keeps white at 4095"""
    q = np.round(k.nodes / [1 / 128, 1 / 128, HUE]).astype(int)
    q[:, :2], q[:, 2] = np.clip(q[:, :2], 0, 255), np.clip(q[:, 2], -127, 127)
    s = np.round(k.slopes * 128).astype(int)
    rest = 4095 - (s[0] + 2 * s[1:16].sum() + s[16])
    f = k.slopes[1:16] * 128 - s[1:16]
    for i in range(abs(rest) // 2):
        s[1 + np.argsort(-f * np.sign(rest))[i % 15]] += np.sign(rest)
    if rest % 2:
        s[16] += np.sign(rest)
    return q, s


def tone_units(k):
    """17 slopes (128 = 1.0) of the curve on the gamma output, 512 units apart on the 13 bit scale; sum 4097 so that 8190 stays 8190"""
    x = np.linspace(0, 1, 1025)
    y = np.interp(x, *k.tone)
    p = np.interp(np.arange(17) / 16, x, y) * 4096
    S = np.zeros((16, 17))
    for i in range(16):
        S[i, :i + 1] += 1
        S[i, 1:i + 2] += 1
    f = np.linalg.lstsq(np.vstack([S[:15], S[15:] * 100, np.diff(np.eye(17), 2, 0) * .3]), np.concatenate([p[1:16], [409700], np.zeros(15)]), rcond=None)[0]
    s = np.clip(np.round(f), 0, 1023).astype(int)
    rest = 4097 - (s[0] + 2 * s[1:16].sum() + s[16])
    for i in range(abs(rest) // 2):
        s[1 + (7 * i) % 15] += np.sign(rest)
    if rest % 2:
        s[16] += np.sign(rest)
    return s


def tone_table(s, table):
    """official gamma table (u16, 0..8190) -> own table, in the integer steps that the C code uses"""
    s = np.asarray(s, int)
    p = np.concatenate([[0], np.cumsum(s[:-1] + s[1:])]) * 2
    i = np.minimum(np.asarray(table, int) >> 9, 15)
    d = np.asarray(table, int) - (i << 9)
    y = p[i] + ((s[i] * d + ((s[i + 1] - s[i]) * d * d >> 10)) >> 7)
    return np.clip(y, 0, 8190).astype(np.uint16)


def official_gamma(n=0):
    with open(os.path.join(M.ROOT, "img", "data.bin"), "rb") as f:
        f.seek((0xC09EF75C, 0xC09F075C)[n] - 0xC09B0000)
        return np.frombuffer(f.read(4096), "<u2")


def from_units(q, s, B=None, tone=None):
    k = Look(q * [1 / 128, 1 / 128, HUE], np.asarray(s) / 128, M.A0, M.B0 if B is None else np.array(B, float))
    if tone is not None:
        k.tone = (M.GAMMA, tone_table(tone, official_gamma()) / 8190)
    return k


def check(q, s):
    """the same rules as films.record(), and the ones of the loader"""
    q, s = np.asarray(q), np.asarray(s)
    t = NODES + q[:, 2] * 32
    bad = []
    if q[:, :2].min() < 0 or q[:, :2].max() > 255 or abs(q[:, 2]).max() > 127:
        bad.append("node value out of range")
    if (np.diff(t) <= 0).any() or t[0] + 65536 <= t[-1] or t.min() < 0 or t.max() > 65535:
        bad.append("hue targets cross")
    if s.min() < 0 or s.max() > 255 or s[0] + 2 * s[1:16].sum() + s[16] != 4095:
        bad.append("slopes")
    return bad


def record(q, s):
    if check(q, s):
        raise ValueError(", ".join(check(q, s)))
    return b"".join(bytes([int(a), int(b), int(c) & 255]) for a, b, c in q) + bytes(int(x) for x in s)


def matrix_words(m):
    """rows R G B with columns R G B -> the nine words of the hook: RR RG RB, GG GR GB, BB BR BG"""
    m = np.round(m).astype(int)
    return [int(m[r, c]) for r, c in ((0, 0), (0, 1), (0, 2), (1, 1), (1, 0), (1, 2), (2, 2), (2, 0), (2, 1))]


# ------------------------------------------------------------------ report
def score(k, target, c, tag, fades=tuple(M.FADES)):
    """CIEDE2000 per class, worst version of the fade: {class: (before, mean, 95 %)}"""
    want = M.to_lab(np.clip(target(c), 0, 1))
    e0 = M.de2000(M.to_lab(c), want)
    e = [M.de2000(M.to_lab(k(c, f)), want) for f in fades]
    out = {}
    for t in list(dict.fromkeys(tag)):
        m = tag == t
        out[t] = (round(float(e0[m].mean()), 2), round(max(float(x[m].mean()) for x in e), 2), round(max(float(np.percentile(x[m], 95)) for x in e), 2))
    return out


def convert(target, front=False, pictures=(), say=False, seed=5):
    """-> nodes, slopes, matrix B (or None), slopes of the gamma curve (or None)"""
    c, w, tag = samples(pictures, seed)
    sh = Shape(B=front, tone=front)
    v, e = solve(Problem(target, c, w, sh), sh.start(grey_start(target)), steps=30, say=say)
    k = sh.look(v)
    q, s = to_units(k)
    return q, s, np.round(k.B) if front else None, tone_units(k) if front else None


def describe(q, s, B=None, tone=None):
    d = dict(nodes=[dict(node=i, hue_deg=round(float(DEG[i]), 1), hue_origin=int(NODES[i]), luma=int(a), chroma=int(b), turn=int(t),
                         luma_factor=round(a / 128, 3), chroma_factor=round(b / 128, 3), turn_deg=round(t * HUE, 1),
                         registers=dict(luma=int(a) * 4, chroma=int(b) * 32, hue=int(NODES[i] + t * 32))) for i, (a, b, t) in enumerate(np.asarray(q))],
             slopes=[int(x) for x in s], curve_points=films.curve_points(s), record_hex=record(q, s).hex())
    if B is not None:
        d["matrix_B_words"] = matrix_words(B)
        d["matrix_B_rows_rgb"] = np.round(B).astype(int).tolist()
    if tone is not None:
        d["gamma_slopes"] = [int(x) for x in tone]
        d["gamma_points_8190"] = [0] + [int(x) for x in np.cumsum(np.asarray(tone)[:-1] + np.asarray(tone)[1:]) * 2]
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cube")
    ap.add_argument("out")
    ap.add_argument("--front", action="store_true", help="also variant B: chroma matrix and gamma table")
    ap.add_argument("--pictures", nargs="*", default=[], help="more pictures in Standard whose colours count")
    a = ap.parse_args()
    target = lut.Cube.read(a.cube)
    out = dict(source=os.path.basename(a.cube), title=target.title, record="24 x (luma u8 /128, chroma u8 /128, hue s8 x 32/65536 turn), 17 x slope u8 /128")
    c, _, tag = samples(a.pictures, seed=77)
    for name, m in (("A", False), ("B", True))[:1 + a.front]:
        q, s, B, tone = convert(target, m, a.pictures)
        d = describe(q, s, B, tone)
        d["ciede2000_before_mean_p95"] = score(from_units(q, s, B, tone), target, c, tag)
        out[name] = d
        print(name, json.dumps(d["ciede2000_before_mean_p95"]))
        print("  ", d["record_hex"], d.get("matrix_B_words", ""), d.get("gamma_slopes", ""))
    json.dump(out, open(a.out, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
