"""Comparison picture: rows Standard | LUT | camera variant A | (variant B), columns chart, gradients, pictures.
    python tools/lut_sheet.py MY_LOOK.json MY.cube OUT.png PICTURE.jpg ..."""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cube2look as K
from cube2look import M, films, lut

W, H, GAP = 330, 240, 6


def gradients():
    """grey ramp, grey steps, hue circle at three levels with chroma falling to grey"""
    a = np.zeros((H, W, 3))
    x = np.linspace(0, 1, W)
    a[:34] = x[None, :, None]
    a[36:62] = (np.floor(x * 16.999) / 16)[None, :, None]
    h = x[None] * 360
    y = 64
    for lum, ch, n in ((.35, .2, 56), (.55, .22, 60), (.75, .16, 56)):
        c = ch * np.linspace(1, 0, n)[:, None] * np.ones((1, W))
        yy = np.full(c.shape, lum)
        c = M.limit(yy, c, np.repeat(h, n, 0))
        a[y:y + n] = np.clip(M.rgb_of(yy, c, np.repeat(h, n, 0)), 0, 1)
        y += n + 2
    return a


def chart():
    a = films.chart()
    im = Image.fromarray((a * 255 + .5).astype(np.uint8)).resize((W, H), Image.NEAREST)
    return np.asarray(im, float) / 255


def picture(f):
    im = Image.open(f).convert("RGB")
    w = round(im.width * H / im.height)
    im = im.resize((w, H), Image.LANCZOS)
    t = (w - W) // 2
    return np.asarray(im.crop((t, 0, t + W, H)), float) / 255


def look_of(d):
    q = [(n["luma"], n["chroma"], n["turn"]) for n in d["nodes"]]
    return K.from_units(np.array(q), d["slopes"], d.get("matrix_B_rows_rgb"), d.get("gamma_slopes"))


def main():
    js, cube, out, pics = json.load(open(sys.argv[1], encoding="utf-8")), lut.Cube.read(sys.argv[2]), sys.argv[3], sys.argv[4:]
    cols = [chart(), gradients()] + [picture(p) for p in pics]
    rows = [("Standard (input)", lambda a: a), ("LUT %s" % (js.get("title") or js["source"]), lambda a: np.clip(cube(a), 0, 1))]
    for n in ("A", "B"):
        if n in js:
            k = look_of(js[n])
            rows.append(("camera, variant " + n, lambda a, k=k: k(a, "25")))
    L = 26
    im = Image.new("RGB", (len(cols) * (W + GAP) - GAP, len(rows) * (H + L)), (40, 40, 40))
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 17)
    for j, (n, f) in enumerate(rows):
        d.text((6, j * (H + L) + 1), n, font=font, fill=(235, 235, 235))
        for i, c in enumerate(cols):
            im.paste(Image.fromarray((f(c) * 255 + .5).astype(np.uint8)), (i * (W + GAP), j * (H + L) + L))
    im.save(out)
    print(out, im.size)


if __name__ == "__main__":
    main()
