# -*- coding: utf-8 -*-
"""Forward model of the colour part of the YI M1 (firmware 3.2-cn), corrected version of the one in tools/lut.py + tools/films.py.

    camera RGB (linear, white balanced)
      -> RGBLMAT A (luma path) and B (chroma path)      512 = 1.0
      -> main gamma table, 2048 entries                 one table for all channels
      -> YCMAT                                          Y from path A, Cb/Cr from path B
      -> CEQ, 24 hue nodes: luma factor, chroma factor, turn of the hue; linear between nodes
      -> CEQ_YGAM, 17 slopes, quadratic pieces
      -> CEQ_CLIP, limit of the chroma at the edge of sRGB, 16 hue nodes

Read or run in the emulator: all numbers, units and register values.  Inferred: the order of the blocks and the linear blend between
the nodes.  Unknown: how the luma factor fades out towards grey; FADES holds the versions that the fit has to survive.
Differences to tools/lut.py: looks are relative to Standard, limit at the gamut edge instead of clipping R, G, B, both matrices, the
fade is a parameter, curve ends at 4095 and starts at 0 as in the record."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import films                                                                  # noqa: E402
import lut                                                                    # noqa: E402
from films import DEG, NODES                                                  # noqa: E402

to_lab, de2000 = lut.to_lab, lut.de2000

# ------------------------------------------------------------------ numbers of the firmware
A0 = np.array([[827, -330, 15], [-69, 570, 11], [28, -164, 648]], float)       # RGBLMAT A, rows R G B, columns R G B
B0 = np.array([[827, -330, 15], [-39, 570, -19], [48, -184, 648]], float)      # RGBLMAT B
YC = np.array([1225, 2404, 467]) / 4096
CC = np.array([[-90, 360], [320, -42]]) / 512                                 # Cb, Cr from (R-G, B-G)
STD_RAW = np.array([[512, 4096, 0]] * 11 + [[512, 4800, 2075], [512, 4800, 2065], [512, 4800, 0]] + [[512, 4096, 0]] * 2
                   + [[420, 5600, 0]] * 2 + [[512, 4096, 0]] * 2 + [[460, 4400, 0]] * 4, float)
STD = STD_RAW / [512, 4096, 65536 / 360]                                      # luma factor, chroma factor, turn in degrees
CLIP_L = np.array([872, 1278, 1685, 1530, 1375, 1220, 2018, 2817, 3615, 2993, 2395, 2550, 2705, 2860, 1672, 465]) / 4096
CLIP_C = np.array([7375, 7545, 8714, 7634, 7718, 7875, 7440, 7199, 8267, 7292, 8714, 7650, 7762, 8612, 7263, 8267]) / 16384
CLIP_H = np.array([1982, 6014, 9401, 12693, 16428, 19777, 23257, 27388, 31087, 36789, 42169, 45461, 49196, 52545, 58072, 63855]) * 360 / 65536
GAMMA = lut.main_gamma()
GX = np.arange(2048) / 2047
# fade of the luma factor towards grey: weight as a function of the chroma that enters the equaliser
FADES = {"15": lambda c: np.minimum(c / .15, 1), "25": lambda c: np.minimum(c / .25, 1), "25open": lambda c: np.minimum(c / .25, 2),
         "06": lambda c: np.minimum(c / .0625, 1)}


def ring(x, v, h):
    """linear interpolation on the hue circle; x ascending degrees, v (n, k)"""
    xx = np.concatenate([[x[-1] - 360], x, [x[0] + 360]])
    vv = np.concatenate([v[-1:], v, v[:1]])
    i = np.clip(np.searchsorted(xx, h, side="right") - 1, 0, len(xx) - 2)
    f = ((h - xx[i]) / (xx[i + 1] - xx[i]))[..., None]
    return vv[i] * (1 - f) + vv[i + 1] * f


def ych(rgb):
    return films._to_ych(rgb)


def rgb_of(y, c, h):
    """without clipping"""
    cb, cr = c * np.cos(np.radians(h)), c * np.sin(np.radians(h))
    r, b = y + cr / .713, y + cb / .564
    return np.stack([r, (y - .299 * r - .114 * b) / .587, b], -1)


def limit(y, c, h):
    """CEQ_CLIP: triangle black - edge - white at every hue"""
    k = ring(CLIP_H, np.stack([CLIP_L, CLIP_C], 1), h % 360)
    m = k[..., 1] * np.where(y < k[..., 0], y / k[..., 0], (1 - y) / (1 - k[..., 0]))
    return np.minimum(c, np.maximum(m, 0))


def curve(slopes, y):
    """quadratic pieces of the hardware form; slopes 1.0 = 128 register units, input and output 0..1"""
    s = np.asarray(slopes, float)
    p = np.concatenate([[0], np.cumsum(s[:-1] + s[1:])]) / 32 * (4096 / 4095)
    x = np.clip(y, 0, 1) * 4095 / 256
    i = np.minimum(x.astype(int), 15)
    d = x - i
    return np.clip(p[i] + (s[i] * d + (s[i + 1] - s[i]) * d * d / 2) / 16 * (4096 / 4095), 0, 1)


def undo_standard(rgb, fade):
    """finished Standard picture -> luma, chroma, hue in front of the equaliser"""
    y, c, h = ych(rgb)
    f = np.arange(0, 360, .1)
    s = ring(DEG, STD, f)
    out = f + s[:, 2]
    h0 = np.interp(h, np.concatenate([out - 360, out, out + 360]), np.concatenate([f - 360, f, f + 360])) % 360
    s = ring(DEG, STD, h0)
    c0 = c / s[..., 1]
    y0 = np.clip(y / (1 + (s[..., 0] - 1) * FADES[fade](c0)), 0, 1)
    return y0, c0, h0


def gamma(x, tone=None):
    v = np.interp(np.clip(x, 0, 1), GX, GAMMA)
    return v if tone is None else np.interp(v, tone[0], tone[1])


def ycc_in(x, A=A0, B=B0, tone=None):
    """linear camera RGB -> Y, Cb, Cr in front of the equaliser"""
    a, b = gamma(x @ A.T / 512, tone), gamma(x @ B.T / 512, tone)
    d = np.stack([b[..., 0] - b[..., 1], b[..., 2] - b[..., 1]], -1) @ CC.T
    return a @ YC, d[..., 0], d[..., 1]


def camera_rgb(y0, c0, h0, steps=40):
    """linear camera RGB whose picture in front of the equaliser is y0, c0, h0 (Newton); second value: remaining error"""
    want = np.stack([y0, c0 * np.cos(np.radians(h0)), c0 * np.sin(np.radians(h0))], -1)
    d = want[..., 1:] @ np.linalg.inv(CC).T
    g = want[..., 0] - .299 * d[..., 0] - .114 * d[..., 1]
    v = np.clip(np.stack([g + d[..., 0], g, g + d[..., 1]], -1), 0, 1)
    x = np.clip(np.interp(v, GAMMA, GX) @ np.linalg.inv(B0 / 512).T, 0, 1.2)

    def err(x):
        return np.stack(ycc_in(x), -1) - want
    e = err(x)
    for _ in range(steps):
        J = np.empty(x.shape + (3,))
        for k in range(3):
            p = x.copy()
            p[..., k] += 1e-4
            J[..., k] = (err(p) - e) / 1e-4
        n = np.clip(x - .8 * np.linalg.solve(J + 1e-3 * np.eye(3), e[..., None])[..., 0], 0, 1.2)
        en = err(n)
        b = (en ** 2).sum(-1) < (e ** 2).sum(-1)
        x, e = np.where(b[..., None], n, x), np.where(b[..., None], en, e)
    return x, np.sqrt((e ** 2).sum(-1))


class Look:
    """nodes 24 x (luma factor, chroma factor, turn in degrees) as in the record; slopes 17 (1.0 = 128); A, B matrices (512 = 1.0);
    tone = (in, out) on the gamma table, or None"""

    def __init__(self, nodes=STD, slopes=None, A=A0, B=B0, tone=None):
        self.nodes, self.slopes = np.array(nodes, float), np.ones(17) if slopes is None else np.array(slopes, float)
        self.A, self.B, self.tone = A, B, tone

    def equalise(self, y0, c0, h0, fade):
        t = ring(DEG, self.nodes, h0)
        y = curve(self.slopes, np.clip(y0 * (1 + (t[..., 0] - 1) * FADES[fade](c0)), 0, 1))
        h = (h0 + t[..., 2]) % 360
        c = limit(y, c0 * t[..., 1], h)
        self.over = c0 * t[..., 1] - c                                        # chroma that the limit at the gamut edge has cut off
        return y, c, h

    def same_front(self):
        return self.A is A0 and self.B is B0 and self.tone is None

    def finish(self, y0, c0, h0, fade):
        return np.clip(rgb_of(*self.equalise(y0, c0, h0, fade)), 0, 1)

    def __call__(self, rgb, fade="25", x=None):
        """finished Standard picture -> picture with this look"""
        y0, c0, h0 = undo_standard(rgb, fade)
        if not self.same_front():
            x = camera_rgb(y0, c0, h0)[0] if x is None else x
            y0, cb, cr = ycc_in(x, self.A, self.B, self.tone)
            c0, h0 = np.hypot(cb, cr), np.degrees(np.arctan2(cr, cb)) % 360
        return self.finish(y0, c0, h0, fade)


if __name__ == "__main__":
    rng = np.random.default_rng(1)
    c = rng.uniform(.05, .95, (4000, 3))
    for f in FADES:
        y0, c0, h0 = undo_standard(c, f)
        r = Look()(c, f)
        x, e = camera_rgb(y0, c0, h0)
        ok = (limit(*ych(c)) >= ych(c)[1] - 1e-6)
        print("fade %-6s Standard comes back: worst %.4f inside the limit (%d of %d colours); camera RGB found within 0.002: %.1f %%" %
              (f, np.abs(r - c)[ok].max(), ok.sum(), len(c), 100 * (e < .002).mean()))
