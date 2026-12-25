#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The film looks: definition, conversion to firmware records, approximate preview.

A colour look is described by anchors on the hue circle.  Hue is the angle of
(Cb, Cr) the way the camera's colour table uses it:

    magenta 52   red 109   skin 125-135   orange 140   yellow 171
    foliage 180-205   green 232   cyan 289   sky 315-330   blue 351

Each anchor is (hue, luminance factor, chroma factor, hue shift in degrees),
relative to the neutral table.  The camera's own Standard look is not neutral:
foliage is 1.17 x more colourful and turned 11 degrees towards green, sky is
1.37 x more colourful and 0.82 x darker (see STANDARD).

The tone curve is given by points (input, output) in 0..1 on top of the normal
rendering; it is converted to the 17 slopes that the firmware record holds.

    python tools/films.py                 numbers of all looks
    python tools/films.py preview OUT.png  picture...   approximate comparison
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# hue of the 16 + 8 nodes (firmware units, 65536 = 360 degrees)
NODES = np.array([2000, 7983, 13513, 19673, 23125, 23441, 23613, 24563, 25913, 28125, 29563, 32925, 34735, 41233,
                  51291, 55819, 57555, 57679, 59749, 59885, 60365, 62165, 62259, 64843])
DEG = NODES * 360 / 65536

# the official Standard table: luminance, chroma, hue shift per node
STANDARD = np.array([[1, 1, 0]] * 11 + [[1, 1.172, 11.4], [1, 1.172, 11.3], [1, 1.172, 0]] + [[1, 1, 0]] * 2
                    + [[.82, 1.367, 0]] * 2 + [[1, 1, 0]] * 2 + [[.898, 1.074, 0]] * 4, float)

LOOKS = {
    # deep, brilliant slide film: strong greens and blues, firm contrast; skin, red and yellow kept in check
    "vivid": dict(
        name="艳丽正片", english="Vivid Slide", mode=0x18,
        hue=[(20, .92, 1.24, 0), (52, .94, 1.22, 0), (90, .93, 1.15, 0), (109, .93, 1.12, 1), (127, .98, 1.10, 0),
             (143, .98, 1.11, 0), (160, 1.0, 1.12, 0), (176, .97, 1.20, 7), (192, .92, 1.36, 13), (226, .90, 1.36, 4),
             (260, .92, 1.28, 0), (285, .90, 1.28, 3), (308, .84, 1.38, 3), (318, .80, 1.45, 3), (331, .80, 1.38, 2),
             (345, .84, 1.30, 0), (356, .88, 1.28, 0)],
        curve=[(0, 0), (.0625, .047), (.125, .100), (.25, .229), (.375, .370), (.5, .518), (.625, .662), (.75, .795),
               (.875, .912), (1, 1)]),
    # everyday negative: warm skin, blue-green foliage, muted purple, clear teal sky, soft toe, strong middle tones
    "negative": dict(
        name="经典负片", english="Classic Neg", mode=0x27,
        hue=[(20, 1.0, .74, 4), (52, .98, .80, 6), (90, .96, .98, 5), (109, .95, 1.04, 5), (127, 1.0, .98, 3),
             (143, 1.0, .96, 0), (160, .99, .88, -4), (176, .96, .80, 4), (192, .92, .80, 17), (226, .90, .78, 12),
             (260, .92, .80, 6), (285, .95, .86, 0), (308, .95, .98, -8), (318, .94, 1.04, -11), (331, .93, .94, -10),
             (345, .93, .80, -6), (356, .95, .76, -2)],
        curve=[(0, 0), (.0625, .068), (.125, .122), (.25, .236), (.375, .372), (.5, .520), (.625, .664), (.75, .790),
               (.875, .899), (1, 1)]),
    # subdued documentary slide: low colour, steel-blue sky, olive foliage, deep brick red, dense shadows
    "chrome": dict(
        name="经典正片", english="Classic Slide", mode=0x01,
        hue=[(20, .95, .66, 0), (52, .94, .68, 2), (90, .90, .80, 2), (109, .89, .82, 3), (127, .96, .84, 2),
             (143, .97, .82, 2), (160, .97, .76, 0), (176, .94, .72, -2), (192, .90, .72, -2), (226, .87, .68, -4),
             (260, .89, .70, 0), (285, .89, .76, -2), (308, .83, .82, -4), (318, .80, .84, -5), (331, .82, .76, -5),
             (345, .87, .70, -4), (356, .92, .67, -2)],
        curve=[(0, 0), (.0625, .049), (.125, .102), (.25, .222), (.375, .350), (.5, .487), (.625, .626), (.75, .759),
               (.875, .884), (1, 1)]),
    # black and white film with a yellow filter: skin a little brighter, blue sky a little darker, dense shadows
    "silver": dict(
        name="银盐黑白", english="Silver B&W", mode=0x26, weights=(224, 256, 32),
        curve=[(0, 0), (.0625, .045), (.125, .096), (.25, .218), (.375, .348), (.5, .485), (.625, .628), (.75, .768),
               (.875, .896), (1, 1)]),
}
ORDER = ["vivid", "negative", "chrome"]           # record order = MODE_SLOTS in film_code.py


# ------------------------------------------------------------------ hue table
def table(look):
    """24 x (luminance, chroma, hue shift) sampled at the camera's nodes."""
    a = sorted(look["hue"])
    h = np.array([a[-1][0] - 360] + [p[0] for p in a] + [a[0][0] + 360], float)
    out = np.empty((24, 3))
    for k in range(3):
        v = np.array([a[-1][k + 1]] + [p[k + 1] for p in a] + [a[0][k + 1]], float)
        out[:, k] = np.interp(DEG, h, v)
    return out


def quantise(t):
    """-> firmware units (u8 luminance, u8 chroma, s8 hue)."""
    q = np.empty((24, 3), int)
    q[:, 0] = np.round(t[:, 0] * 128)
    q[:, 1] = np.round(t[:, 1] * 128)
    q[:, 2] = np.round(t[:, 2] * 65536 / 360 / 32)
    return q


def dequantise(q):
    return np.stack([q[:, 0] / 128, q[:, 1] / 128, q[:, 2] * 32 * 360 / 65536], 1)


# ----------------------------------------------------------------- tone curve
def slopes(points):
    """17 slopes (128 = 1.0) of the quadratic spline through the points.

    The hardware form forces  y[i+1] - y[i] = s[i] + s[i+1].  An exact fit of
    all points would make the slopes oscillate (the official curves do), so
    this looks for the smoothest slopes that stay close to the points and end
    exactly at 4095."""
    x, y = np.array(points, float).T
    n = len(x)
    if n < 2 or (x[0], y[0]) != (0, 0) or (x[-1], y[-1]) != (1, 1) or (np.diff(x) <= 0).any() or (np.diff(y) <= 0).any():
        raise ValueError("明暗曲线的第一个点必须是 (0, 0)，最后一个点必须是 (1, 1)，中间的点必须一个比一个大：%s" % (points,))
    # smooth reference: monotone cubic (Fritsch-Carlson) through the points
    d = np.diff(y) / np.diff(x)
    m = np.empty(n)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, n - 1):
        w1, w2 = 2 * (x[i + 1] - x[i]) + (x[i] - x[i - 1]), (x[i + 1] - x[i]) + 2 * (x[i] - x[i - 1])
        m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    X = np.arange(17) / 16
    k = np.clip(np.searchsorted(x, X, side="right") - 1, 0, n - 2)
    h = x[k + 1] - x[k]
    t = (X - x[k]) / h
    Y = ((1 + 2 * t) * (1 - t) ** 2 * y[k] + t * (1 - t) ** 2 * h * m[k]
         + t * t * (3 - 2 * t) * y[k + 1] + t * t * (t - 1) * h * m[k + 1]) * 4095
    # least squares: points (weight 1) and second differences of the slopes (weight 6)
    A = np.zeros((16, 17))
    for i in range(16):
        A[i] = A[i - 1] if i else 0
        A[i, i] += 1
        A[i, i + 1] += 1
    D = np.zeros((15, 17))
    for i in range(15):
        D[i, i:i + 3] = 1, -2, 1
    M = np.vstack([A[:15], D * 6, A[15:] * 1000])
    s = np.linalg.lstsq(M, np.concatenate([Y[1:16], np.zeros(15), [4095 * 1000]]), rcond=None)[0]
    q = np.round(s).astype(int)
    # rounding: s0 and s16 count once, the others twice; put the rest where it hurts least
    rest = 4095 - (q[0] + 2 * q[1:16].sum() + q[16])
    order = np.argsort(-(s[1:16] - q[1:16]) * np.sign(rest))
    for i in range(abs(rest) // 2):
        q[1 + order[i % 15]] += np.sign(rest)
    if rest % 2:
        q[16] += np.sign(rest)
    assert q[0] + 2 * q[1:16].sum() + q[16] == 4095
    return q


def curve_points(s):
    y = [0]
    for i in range(16):
        y.append(y[-1] + int(s[i]) + int(s[i + 1]))
    return y


def curve_eval(s, v):
    """v in 0..1 -> 0..1, the quadratic pieces the hardware form implies."""
    p = np.array(curve_points(s), float)
    x = np.clip(v, 0, 1) * 4095
    i = np.minimum((x // 256).astype(int), 15)
    d = x - 256 * i
    s = np.asarray(s, float)
    return np.clip((p[i] + (s[i] * d + (s[i + 1] - s[i]) * d * d / 512) / 128) / 4095, 0, 1)


# -------------------------------------------------------------------- records
def record(key):
    """bytes for film_code.patches()"""
    look = LOOKS[key]
    s = slopes(look["curve"])
    if not (0 <= min(s) and max(s) <= 255):
        raise ValueError(key + ": slope out of range")
    tail = bytes(int(v) for v in s)
    if "hue" not in look:
        return tail
    q = quantise(table(look))
    target = NODES + q[:, 2] * 32
    if q[:, :2].min() < 0 or q[:, :2].max() > 255 or abs(q[:, 2]).max() > 127:
        raise ValueError(key + ": table value out of range")
    if (np.diff(target) <= 0).any() or target[0] + 65536 <= target[-1] or target.min() < 0 or target.max() > 65535:
        raise ValueError(key + ": the hue targets cross each other")
    head = b"".join(bytes([int(a), int(b), int(c) & 255]) for a, b, c in q)
    return head + tail


def patches():
    import film_code
    return film_code.patches([record(k) for k in ORDER], record("silver"), LOOKS["silver"]["weights"])


# -------------------------------------------------------------------- preview
def _to_ych(rgb):
    y = rgb @ np.array([.299, .587, .114])
    cb, cr = .564 * (rgb[..., 2] - y), .713 * (rgb[..., 0] - y)
    return y, np.hypot(cb, cr), np.degrees(np.arctan2(cr, cb)) % 360


def _to_rgb(y, c, h):
    cb, cr = c * np.cos(np.radians(h)), c * np.sin(np.radians(h))
    r, b = y + cr / .713, y + cb / .564
    return np.clip(np.stack([r, (y - .299 * r - .114 * b) / .587, b], -1), 0, 1)


def _circ(t):
    x = np.concatenate([[DEG[-1] - 360], DEG, [DEG[0] + 360]])
    f = np.arange(0, 360, .25)
    return f, np.stack([np.interp(f, x, np.concatenate([[t[-1, k]], t[:, k], [t[0, k]]])) for k in range(3)], 1)


def simulate(rgb, key):
    """What a picture taken with Standard would roughly look like with a film
    look.  rgb: float array 0..1.  Undoes the Standard table, applies the look."""
    look = LOOKS[key]
    if key == "silver":
        lin = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
        # weights act on sensor colours; Standard matrix (rows R, G, B; columns R, G, B) turns those into sRGB
        std = np.array([[827, -330, 15], [11, 570, -69], [28, -164, 648]]) / 512
        w = np.array(look["weights"]) / 512 @ np.linalg.inv(std)
        g = np.clip(lin @ w, 0, 1)
        g = np.where(g <= .0031308, g * 12.92, 1.055 * g ** (1 / 2.4) - .055)
        return np.repeat(curve_eval(slopes(look["curve"]), g)[..., None], 3, -1)
    y, c, h = _to_ych(rgb)
    f, std = _circ(STANDARD)
    out = f + std[:, 2]                                   # hue after Standard -> hue before
    h0 = np.interp(h, np.concatenate([out - 360, out, out + 360]), np.concatenate([f - 360, f, f + 360])) % 360
    i = np.minimum((h0 * 4).astype(int), len(f) - 1)
    c0 = c / std[i, 1]
    w = np.clip(c0 / .15, 0, 1)
    y0 = np.clip(y / (1 + (std[i, 0] - 1) * w), 0, 1)
    film = _circ(dequantise(quantise(table(look))))[1]
    y1 = curve_eval(slopes(look["curve"]), y0 * (1 + (film[i, 0] - 1) * w))
    return _to_rgb(y1, c0 * film[i, 1], h0 + film[i, 2])


def chart():
    """colour patches: memory colours, saturated colours, greys"""
    p = [(115, 82, 68), (204, 152, 130), (226, 180, 150), (240, 205, 180), (98, 122, 157), (110, 160, 215), (60, 110, 190),
         (87, 108, 67), (120, 135, 60), (60, 120, 60), (214, 126, 44), (231, 199, 31), (175, 54, 60), (200, 30, 40),
         (187, 86, 149), (94, 60, 108), (56, 61, 150), (8, 133, 161), (103, 189, 170), (160, 188, 64), (243, 243, 242),
         (160, 160, 160), (85, 85, 85), (35, 35, 35)]
    a = np.zeros((4 * 60, 6 * 60, 3))
    for i, c in enumerate(p):
        r, k = divmod(i, 6)
        a[r * 60 + 3:r * 60 + 57, k * 60 + 3:k * 60 + 57] = np.array(c) / 255
    return a


def preview(out, files, height=200):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 20)
    cols = [("标准（原厂）", None)] + [(LOOKS[k]["name"], k) for k in ("vivid", "negative", "chrome", "silver")]
    pics = []
    for f in files:
        if f == "chart":
            im = Image.fromarray((chart() * 255).astype(np.uint8))
        else:
            im = Image.open(f).convert("RGB")
        w = 300
        im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        if im.height > height:
            t = (im.height - height) // 2
            im = im.crop((0, t, w, t + height))
        pics.append(np.asarray(im, float) / 255)
    W = 300 * len(cols) + 6 * (len(cols) - 1)
    H = 34 + sum(p.shape[0] + 6 for p in pics)
    sheet = Image.new("RGB", (W, H), (24, 24, 24))
    d = ImageDraw.Draw(sheet)
    for i, (n, k) in enumerate(cols):
        d.text((i * 306 + 8, 3), n, font=font, fill=(235, 235, 235))
        y = 34
        for p in pics:
            r = p if k is None else simulate(p, k)
            sheet.paste(Image.fromarray((r * 255 + .5).astype(np.uint8)), (i * 306, y))
            y += p.shape[0] + 6
    sheet.save(out)
    print(out, sheet.size)


def main():
    if len(sys.argv) > 3 and sys.argv[1] == "preview":
        return preview(sys.argv[2], sys.argv[3:])
    for k, look in LOOKS.items():
        s = slopes(look["curve"])
        print("==", k, look["name"], "mode %#x" % look["mode"], "record", len(record(k)), "bytes")
        print("   slopes", list(map(int, s)))
        print("   points", curve_points(s))
        if "hue" in look:
            t = dequantise(quantise(table(look)))
            for n, (a, b) in enumerate(zip(t, STANDARD)):
                print("   node %2d hue %5.1f  lum %.2f (std %.2f)  chroma %.2f (%.2f)  hue %+5.1f (%+.1f)" %
                      (n, DEG[n], a[0], b[0], a[1], b[1], a[2], b[2]))


if __name__ == "__main__":
    main()
