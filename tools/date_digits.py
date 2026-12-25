"""Own seven segment digits for the date in the photo -> src/module/stamp_data.h.     python tools/date_digits.py
Three small maps of the distance to a segment (upper bar, middle bar, upper left bar; everything else by mirroring) and one for the apostrophe,
one byte a point, 0 = deep inside, 255 = no light any more; and the light that belongs to a distance (weight for the brightness, weight for the colour).
Units: 1 = one point of the map; a digit is H = 21 points high and W = 12 wide."""
import os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
H, W, T, R = 21, 12, 2.9, 5                     # height, width, thickness of a bar, how far the light reaches around it
GAP = 0.42                                      # half of the dark line between two bars, measured along the bar
PITCH, GROUP, TICK = 16, 8, 6                   # from digit to digit, more between two numbers, place for the apostrophe
STEPS = 38                                      # values a point of distance is worth; the scale starts IN points inside
IN = 1.6
SOFT, GAIN = 0.65, 138


def poly(P):
    """signed distance (minus = inside) to a convex polygon given clockwise on the screen (y down)"""
    P = np.array(P, float)

    def f(x, y):
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float)); out = np.full(x.shape, 1e9); side = np.full(x.shape, -1e9)
        for a, b in zip(P, np.roll(P, -1, 0)):
            e = b - a; L = np.hypot(*e); t = np.clip(((x - a[0]) * e[0] + (y - a[1]) * e[1]) / L ** 2, 0, 1)
            out = np.minimum(out, np.hypot(x - a[0] - t * e[0], y - a[1] - t * e[1])); side = np.maximum(side, ((x - a[0]) * e[1] - (y - a[1]) * e[0]) / L)
        return np.where(side > 0, out, -out)
    return f


g, M, t = GAP * 1.414, H / 2, T
TOP = poly([(g, 0), (W - g, 0), (W - t - g, t), (t + g, t)])
MID = poly([(t / 2 + g, M), (t + g, M - t / 2), (W - t - g, M - t / 2), (W - t / 2 - g, M), (W - t - g, M + t / 2), (t + g, M + t / 2)])
LEFT = poly([(0, g), (t, t + g), (t, M - t / 2 - g), (t / 2, M - g), (0, M - g)])
MARK = poly([(0.2, 0), (3.2, 0), (2.4, 6.6), (1.0, 6.6)])
#        name  function  x0 x1 y0 y1 of the points (both ends are in)
MAPS = [("top", TOP, -R, W + R, -R, 3 + R), ("mid", MID, -R, W + R, 9 - R, 12 + R), ("left", LEFT, -R, 3 + R, -R, 10 + R), ("mark", MARK, -R, 3 + R, -R, 7 + R)]
LIT = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F]              # bars a b c d e f g = bits 0..6


def code(d):
    return np.clip(np.round((d + IN) * STEPS), 0, 255).astype(np.uint8)


def table(m):
    n, f, x0, x1, y0, y1 = m
    return code(f(*np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))))


def light():
    """what a distance code / 2 (0..127) adds: brightness 0..GAIN (of 256), colour 0..255 (of 256)"""
    d = (np.arange(128) * 2 + 0.5) / STEPS - IN
    s = np.clip((SOFT - d) / (2 * SOFT), 0, 1); core = s * s * (3 - 2 * s)                                     # the bar with its soft edge
    e = R - 0.1; x = np.clip(d + 0.2, 0, None); halo = np.exp(-x / 2.6) * np.clip(1 - x / (e + 0.2), 0, 1) ** 1.2      # light spread in the film; 0 at the border of the maps
    y, c = 1 - (1 - core) * (1 - 0.44 * halo), 1 - (1 - core) * (1 - 0.80 * halo)
    y, c = np.round(GAIN * y).astype(int), np.round(255 * c).astype(int); y[c < 3] = c[c < 3] = 0
    return y, c


def text(year, month, day):
    """[(kind, x, value)] of the line and its width; kind 'mark' or a digit; one digit months and days keep the place empty, as on film"""
    out, x = [("mark", 0, 0)], TICK
    for i, v in enumerate((year % 100, month, day)):
        x += GROUP if i else 0
        for j, q in enumerate((v // 10, v % 10)):
            if j or q or i == 0: out.append(("digit", x, q))
            x += PITCH
    return out, x - (PITCH - W)


if __name__ == "__main__":
    y, c = light()
    s = ["/* made by tools/date_digits.py: distance to a bar of a digit, light for a distance */", "#define DIGIT_H %d" % H, "#define DIGIT_W %d" % W, "#define REACH %d" % R,
         "#define PITCH %d" % PITCH, "#define GROUP %d" % GROUP, "#define TICK %d" % TICK]
    n = 0
    for m in MAPS:
        t_ = table(m); n += t_.size
        s.append("static const u8 bar_%s[%d][%d] = {%s};" % (m[0], *t_.shape, ", ".join("{" + ",".join(map(str, r)) + "}" for r in t_)))
    s.append("static const u32 light[128] = {%s};      /* brightness + 65536 x colour */" % ",".join(hex(a + 65536 * b) for a, b in zip(y, c)))
    s.append("static const u8 lit[10] = {%s};" % ",".join(map(str, LIT)))
    open(os.path.join(HERE, "..", "src", "module", "stamp_data.h"), "w", newline="\n").write("\n".join(s) + "\n")
    print("maps", n, "bytes, light 512")
