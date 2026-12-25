#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Turn a colour LUT (.cube) into settings of the YI M1's own colour stage.

The camera has no 3D table.  What it has, in this order (notes/isp_bottomup.md):

  1. two 3x3 matrices on linear RGB: A feeds luma, B feeds chroma
  2. one gamma table for all channels
  3. RGB -> YCbCr with four chroma factors
  4. the colour equaliser: 24 hues, each with a factor for luma and chroma and a turn of the hue
  5. a luma curve with 17 slopes

A LUT is made for finished pictures, so the target is  LUT(picture in Standard).  The fit looks for the settings whose picture
comes closest to that over natural colours.  Out of reach for these blocks: a different tint in shadows and highlights, and
colours that depend on brightness in any other way.

    python tools/lut.py FILE.cube            numbers
    python tools/lut.py FILE.cube OUT.png    comparison: Standard | LUT | camera

The model of steps 4 and 5 is an assumption (see simulate() in films.py) that has not been measured on photos yet."""
import io
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import films                                                                  # noqa: E402
from films import DEG, STANDARD                                               # noqa: E402

ORIGIN = .15                                                                  # chroma at which the luma factor acts fully (assumed)


# ------------------------------------------------------------------ .cube files
class Cube:
    """1D or 3D table; call it with colours (..., 3) in 0..1"""

    def __init__(self, size, data, lo=(0, 0, 0), hi=(1, 1, 1), title="", dim=3):
        self.n, self.dim, self.title = size, dim, title
        self.lo, self.hi = np.array(lo, float), np.array(hi, float)
        if (self.hi <= self.lo).any():
            raise ValueError("DOMAIN_MAX must be larger than DOMAIN_MIN")
        data = np.asarray(data, float)
        if not np.isfinite(data).all():
            raise ValueError("the table holds something that is not a number")
        self.t = data.reshape((size, 3) if dim == 1 else (size, size, size, 3))       # 3D: [blue][green][red]

    @classmethod
    def read(cls, src):
        text = src if isinstance(src, str) and "\n" in src else open(src, "rb").read().decode("utf-8-sig", "replace")
        n = dim = None
        lo, hi, title, rows = (0, 0, 0), (1, 1, 1), "", []
        for k, ln in enumerate(text.splitlines(), 1):
            ln = ln.strip()
            if not ln or ln[0] == "#":
                continue
            m = re.match(r'TITLE\s+"?(.*?)"?\s*$', ln, re.I)
            if m:
                title = m[1]
                continue
            f = ln.split()
            w = f[0].upper()
            if w in ("LUT_3D_SIZE", "LUT_1D_SIZE"):
                n, dim = int(f[1]), int(w[4])
                if not 2 <= n <= (256 if dim == 3 else 65536):
                    raise ValueError("table size %d" % n)
            elif w == "DOMAIN_MIN":
                lo = [float(x) for x in f[1:4]]
            elif w == "DOMAIN_MAX":
                hi = [float(x) for x in f[1:4]]
            elif w in ("LUT_3D_INPUT_RANGE", "LUT_1D_INPUT_RANGE"):
                lo, hi = [float(f[1])] * 3, [float(f[2])] * 3
            elif re.match(r"[-+.\d]", w):
                if len(f) < 3:
                    raise ValueError("line %d: three numbers expected" % k)
                rows.append([float(x) for x in f[:3]])
            # anything else is a keyword of some program: ignore it
        if n is None:
            raise ValueError("no LUT_3D_SIZE: not a .cube file")
        want = n ** 3 if dim == 3 else n
        if len(rows) != want:
            raise ValueError("%d colours expected, %d found" % (want, len(rows)))
        return cls(n, rows, lo, hi, title, dim)

    def __call__(self, rgb):
        x = np.clip((np.asarray(rgb, float) - self.lo) / (self.hi - self.lo), 0, 1) * (self.n - 1)
        i = np.minimum(x.astype(int), self.n - 2)
        f = x - i
        if self.dim == 1:
            return np.stack([self.t[i[..., k], k] * (1 - f[..., k]) + self.t[i[..., k] + 1, k] * f[..., k] for k in range(3)], -1)
        r, g, b = i[..., 0], i[..., 1], i[..., 2]
        # tetrahedral: walk from the corner along the axes, largest fraction first
        o = np.argsort(-f, -1, kind="stable")
        s = np.take_along_axis(f, o, -1)
        p = np.stack([b, g, r], -1)                                           # index order of the table
        out = self.t[p[..., 0], p[..., 1], p[..., 2]] * (1 - s[..., :1])
        for k in range(3):
            p = p + (np.arange(3) == (2 - o[..., k])[..., None])
            nxt = s[..., k + 1] if k < 2 else 0
            out = out + self.t[p[..., 0], p[..., 1], p[..., 2]] * (s[..., k] - nxt)[..., None]
        return out


# ----------------------------------------------------------------- colour spaces
def to_lab(rgb):
    c = np.clip(rgb, 0, 1)
    lin = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    xyz = lin @ np.array([[.4124564, .2126729, .0193339], [.3575761, .7151522, .1191920], [.1804375, .0721750, .9503041]])
    t = xyz / np.array([.95047, 1, 1.08883])
    f = np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def de2000(p, q):
    """CIEDE2000 between two arrays of Lab colours"""
    L1, a1, b1, L2, a2, b2 = *np.moveaxis(p, -1, 0), *np.moveaxis(q, -1, 0)
    cm = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = .5 * (1 - np.sqrt(cm ** 7 / (cm ** 7 + 25 ** 7)))
    a1, a2 = a1 * (1 + g), a2 * (1 + g)
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1, h2 = np.degrees(np.arctan2(b1, a1)) % 360, np.degrees(np.arctan2(b2, a2)) % 360
    dh = (h2 - h1 + 180) % 360 - 180
    dh = np.where(c1 * c2 == 0, 0, dh)
    dL, dC, dH = L2 - L1, c2 - c1, 2 * np.sqrt(c1 * c2) * np.sin(np.radians(dh / 2))
    L, C = (L1 + L2) / 2, (c1 + c2) / 2
    H = np.where(c1 * c2 == 0, h1 + h2, (h1 + dh / 2) % 360)
    T = 1 - .17 * np.cos(np.radians(H - 30)) + .24 * np.cos(np.radians(2 * H)) + .32 * np.cos(np.radians(3 * H + 6)) - .2 * np.cos(np.radians(4 * H - 63))
    sl = 1 + .015 * (L - 50) ** 2 / np.sqrt(20 + (L - 50) ** 2)
    sc, sh = 1 + .045 * C, 1 + .015 * C * T
    rt = -np.sin(np.radians(60 * np.exp(-((H - 275) / 25) ** 2))) * 2 * np.sqrt(C ** 7 / (C ** 7 + 25 ** 7))
    return np.sqrt((dL / sl) ** 2 + (dC / sc) ** 2 + (dH / sh) ** 2 + rt * dC / sc * dH / sh)


# ------------------------------------------------------------- the camera's stages
def main_gamma():
    """official table 0 (0xC09EF75C): 2048 entries -> 0..1"""
    global _GAMMA
    try:
        return _GAMMA
    except NameError:
        with open(os.path.join(HERE, "..", "img", "data.bin"), "rb") as f:
            f.seek(0xC09EF75C - 0xC09B0000)
            _GAMMA = np.frombuffer(f.read(4096), "<u2").astype(float) / 8190
        return _GAMMA


YC = np.array([[-90, 360], [320, -42]]) / 512                                 # Cb, Cr from (R-G, B-G); Standard factors
YC_INV = np.linalg.inv(YC)
LUMA = np.array([.299, .587, .114])


def neutral(rgb):
    """finished picture in Standard -> the same picture before the colour equaliser: luma, Cb, Cr"""
    y, c, h = films._to_ych(rgb)
    # the camera's chroma is on the scale of the JPEG matrix here, as in films.py
    f, std = films._circ(STANDARD)
    out = f + std[:, 2]
    h0 = np.interp(h, np.concatenate([out - 360, out, out + 360]), np.concatenate([f - 360, f, f + 360])) % 360
    i = np.minimum((h0 * 4).astype(int), len(f) - 1)
    c0 = c / std[i, 1]
    y0 = np.clip(y / (1 + (std[i, 0] - 1) * np.clip(c0 / ORIGIN, 0, 1)), 0, 1)
    return y0, c0 * np.cos(np.radians(h0)), c0 * np.sin(np.radians(h0))


class Look:
    """settings of the camera: nodes 24 x (luma, chroma, turn in degrees), 17 slopes (1.0 = 128), chroma matrix T on linear RGB
    (rows R, G, B; identity = the camera's own matrix B), black = lifted black point of the curve in 0..1"""

    def __init__(self, nodes=None, slopes=None, T=None, black=0.):
        self.nodes = np.tile([1., 1., 0.], (24, 1)) if nodes is None else np.array(nodes, float)
        self.slopes = np.ones(17) if slopes is None else np.array(slopes, float)
        self.T = np.eye(3) if T is None else np.array(T, float)
        self.black = float(black)

    def vector(self):
        n = self.nodes / [1, 1, 60]
        return np.concatenate([n.ravel(), self.slopes, (self.T - np.eye(3)).ravel(), [self.black]])

    @classmethod
    def of(cls, v):
        return cls(v[:72].reshape(24, 3) * [1, 1, 60], v[72:89], v[89:98].reshape(3, 3) + np.eye(3), v[98])

    def curve(self, y):
        """quadratic spline that the hardware makes of the slopes"""
        s = self.slopes
        p = self.black + np.concatenate([[0], np.cumsum(s[:-1] + s[1:])]) / 32
        x = np.clip(y, 0, 1) * 16
        i = np.minimum(x.astype(int), 15)
        d = x - i
        return np.clip(p[i] + (s[i] * d + (s[i + 1] - s[i]) * d * d / 2) / 16, 0, 1)

    def __call__(self, base):
        """base = neutral(picture) -> finished picture"""
        y, cb, cr = base
        if not np.allclose(self.T, np.eye(3)):
            cb, cr = self.chroma(y, cb, cr)
        c, h = np.hypot(cb, cr), np.degrees(np.arctan2(cr, cb)) % 360
        t = self.at(h)
        y1 = self.curve(np.clip(y * (1 + (t[..., 0] - 1) * np.clip(c / ORIGIN, 0, 1)), 0, 1))
        return films._to_rgb(y1, c * t[..., 1], h + t[..., 2])

    def at(self, h):
        x = np.concatenate([[DEG[-1] - 360], DEG, [DEG[0] + 360]])
        n = np.concatenate([self.nodes[-1:], self.nodes, self.nodes[:1]])
        i = np.clip(np.searchsorted(x, h, side="right") - 1, 0, 24)
        f = ((h - x[i]) / (x[i + 1] - x[i]))[..., None]
        return n[i] * (1 - f) + n[i + 1] * f

    def chroma(self, y, cb, cr):
        """the chroma path with another matrix B: back through YCMAT and gamma, matrix, forward again"""
        d = np.stack([cb, cr], -1) @ YC_INV.T                                 # R'-G', B'-G'
        g = y - .299 * d[..., 0] - .114 * d[..., 1]
        t, x = main_gamma(), np.arange(2048) / 2047
        lin = np.interp(np.clip(np.stack([g + d[..., 0], g, g + d[..., 1]], -1), 0, 1), t, x) @ self.T.T
        w = np.interp(np.clip(lin, 0, 1), x, t)
        e = np.stack([w[..., 0] - w[..., 1], w[..., 2] - w[..., 1]], -1) @ YC.T
        return e[..., 0], e[..., 1]


# ---------------------------------------------------------------------- the fit
def samples(n=2600, seed=5):
    """colours of natural pictures (the camera's own sample photos), greys and a coarse grid -> colours, weights"""
    from PIL import Image
    import mock_camera
    rnd = np.random.default_rng(seed)
    pix = []
    for b in mock_camera.TEMPLATES:
        a = np.asarray(Image.open(io.BytesIO(b)).convert("RGB").resize((96, 72), Image.LANCZOS), float).reshape(-1, 3) / 255
        pix.append(a[rnd.permutation(len(a))[:n // len(mock_camera.TEMPLATES)]])
    pix = np.concatenate(pix)
    pix = pix * rnd.uniform(.35, 1.25, (len(pix), 1))                         # other exposures of the same colours
    grey = np.repeat(np.linspace(0, 1, 65)[:, None], 3, 1)
    g = np.linspace(.08, .92, 6)
    grid = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3)
    c = np.clip(np.concatenate([pix, grey, grid]), 0, 1)
    w = np.concatenate([np.full(len(pix), 1.), np.full(65, 5.), np.full(len(grid), .55)])
    return c, w


GAP = np.diff(np.concatenate([DEG, [DEG[0] + 360]]))


def penalty(k, tint):
    """keeps neighbouring nodes alike and everything near neutral where the pictures say nothing"""
    n = (k.nodes - [1, 1, 0]) * [12, 9, .35]
    d = (np.roll(n, -1, 0) - n) / np.sqrt(np.clip(GAP, 3, 60))[:, None]
    s = np.diff(k.slopes, 2) * 14
    t = (k.T - np.eye(3)).ravel() * (6 if tint else 4000)
    return np.concatenate([d.ravel() * 3, n.ravel() * .35, s, t])


def limits(v):
    v = v.copy()
    v[:72] = np.clip(v[:72].reshape(24, 3), [.2, 0, -.7], [1.95, 1.95, .7]).ravel()
    v[72:89] = np.clip(v[72:89], 0, 6)
    v[98] = np.clip(v[98], 0, .3)
    return v


def fit(lut, tint=True, steps=14, seed=5):
    """-> Look, report"""
    c, w = samples(seed=seed)
    base, want = neutral(c), to_lab(np.clip(lut(c), 0, 1))
    sw = np.sqrt(w)[:, None] / np.sqrt(w.sum()) * 40

    def res(v):
        k = Look.of(v)
        r = to_lab(k(base)) - want
        r = r / np.sqrt(1 + (r * r).sum(-1, keepdims=True) / 400)              # single colours out of reach do not decide
        return np.concatenate([(r * sw).ravel(), penalty(k, tint)])
    # start: greys give the curve
    k = Look()
    y = np.linspace(0, 1, 129)
    g = lut(np.repeat(y[:, None], 3, 1)) @ LUMA
    g = np.maximum.accumulate(np.clip(g, 0, 1))
    k.black = min(float(g[0]), .3)
    p = np.interp(np.arange(17) / 16, y, g)
    k.slopes = np.clip(np.gradient(p, 1 / 16), 0, 6)
    v, mu = limits(k.vector()), 1e-2
    r = res(v)
    e = r @ r
    for _ in range(steps):
        J = np.empty((len(r), len(v)))
        for j in range(len(v)):
            h = 2e-3
            q = v.copy()
            q[j] += h
            J[:, j] = (res(q) - r) / h
        A, b = J.T @ J, J.T @ r
        for _ in range(6):
            q = limits(v - np.linalg.solve(A + mu * np.diag(np.diag(A) + 1e-6), b))
            rq = res(q)
            eq = rq @ rq
            if eq < e:
                break
            mu *= 6
        else:
            break
        gain, v, r, e, mu = e - eq, q, rq, eq, max(mu / 5, 1e-5)
        if gain < 1e-4 * e:
            break
    return Look.of(v)


def errors(lut, k, seed=77):
    """CIEDE2000 on colours that the fit has not seen: (without look, with look) -> mean, 95 %"""
    c, w = samples(1800, seed)
    want, base = to_lab(np.clip(lut(c), 0, 1)), neutral(c)
    m = w == 1
    a, b = de2000(to_lab(c), want)[m], de2000(to_lab(k(base)), want)[m]
    g = w == 5
    return dict(before=(a.mean(), np.percentile(a, 95)), after=(b.mean(), np.percentile(b, 95)), grey=de2000(to_lab(k(base)), want)[g].max())


def main():
    lut = Cube.read(sys.argv[1])
    print("%s: %dD, %d, title %r" % (os.path.basename(sys.argv[1]), lut.dim, lut.n, lut.title))
    k = fit(lut)
    print({a: np.round(b, 2).tolist() for a, b in errors(lut, k).items()})
    print("slopes", np.round(k.slopes * 128).astype(int).tolist(), "black %.3f" % k.black)
    print("matrix", np.round(k.T, 3).tolist())
    for d, n in zip(DEG, k.nodes):
        print("  hue %5.1f  luma %.2f  chroma %.2f  turn %+5.1f" % (d, *n))


if __name__ == "__main__":
    main()
