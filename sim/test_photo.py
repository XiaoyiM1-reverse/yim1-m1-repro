#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Builds synthetic picture files with the inner structure of the M1's own files.

m1()      5184x3888 4:2:2, EXIF thumbnail 160x120 at 0x4000, MPF APP2 at 0x6808,
          second JPEG 1440x1080 at the end (0x8F97A0 of 0x92C560)
plain()   other camera: EXIF with 160x120 thumbnail, optional EOI preview, no MPF
Nothing here comes from a real camera file."""
import io, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))


def pic(w, h, seed=1, noise=0):
    y, x = np.mgrid[0:h, 0:w]
    a = np.stack([(x * 255 // w), (y * 255 // h), ((x + y) * 255 // (w + h))], -1).astype(np.int16)
    if noise:
        r = np.random.default_rng(seed)
        a += r.integers(-noise, noise + 1, a.shape, dtype=np.int16)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.ellipse([w // 4, h // 4, w * 3 // 4, h * 3 // 4], outline=(255, 0, 0), width=max(2, w // 100))
    d.line([0, 0, w, h], fill=(255, 255, 255), width=max(1, w // 200))
    return im


def jpeg(im, q=90, sub=1):
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q, subsampling=sub)
    return b.getvalue()


def strip_app0(j):
    """remove SOI + APP0 so that the rest can follow our own headers"""
    assert j[:2] == b"\xff\xd8"
    i = 2
    while j[i:i + 2] == b"\xff\xe0":
        i += 2 + struct.unpack(">H", j[i + 2:i + 4])[0]
    return j[i:]


def ifd(entries, base, nxt):
    """entries (tag,type,count,valuebytes); returns (ifd bytes, overflow bytes)"""
    n = len(entries)
    size = 2 + 12 * n + 4
    out = struct.pack("<H", n)
    extra = b""
    for t, ty, c, v in sorted(entries):
        if len(v) <= 4:
            out += struct.pack("<HHI", t, ty, c) + v.ljust(4, b"\0")
        else:
            out += struct.pack("<HHII", t, ty, c, base + size + len(extra))
            extra += v + (b"\0" if len(v) & 1 else b"")
    out += struct.pack("<I", nxt)
    return out + extra


def S(v): return struct.pack("<H", v)
def L(v): return struct.pack("<I", v)
def A(s): return s.encode() + b"\0"
def R(a, b): return struct.pack("<II", a, b)


def exif(w, h, thumb, thumb_off, app1_end, make="YI TECHNOLOGY", model="M1", orient=1, interop=True):
    """APP1 that begins at file offset 2; thumbnail at file offset thumb_off; ends at app1_end"""
    T = 12                                   # file offset of the TIFF header
    ex = [(0x829A, 5, 1, R(1, 100)), (0x829D, 5, 1, R(28, 10)), (0x8827, 3, 1, S(200)), (0x9000, 7, 4, b"0230"),
          (0x9003, 2, 20, A("2026:12:20 12:00:00")), (0x9004, 2, 20, A("2026:12:20 12:00:00")),
          (0x9101, 7, 4, b"\1\2\3\0"), (0xA000, 7, 4, b"0100"), (0xA001, 3, 1, S(1)),
          (0xA002, 4, 1, L(w)), (0xA003, 4, 1, L(h))]
    i0 = [(0x010E, 2, 4, A("   ")), (0x010F, 2, len(make) + 1, A(make)), (0x0110, 2, len(model) + 1, A(model)),
          (0x0112, 3, 1, S(orient)), (0x011A, 5, 1, R(350, 1)), (0x011B, 5, 1, R(350, 1)), (0x0128, 3, 1, S(2)),
          (0x0131, 2, 7, A("3.2-cn")), (0x0132, 2, 20, A("2026:12:20 12:00:00")), (0x0213, 3, 1, S(1)), (0x8769, 4, 1, L(0))]
    a = ifd(i0, 8, 0)
    eo = 8 + len(a)
    i0[-1] = (0x8769, 4, 1, L(eo))
    if interop:                              # DCF: interoperability IFD, index R98
        ex.append((0xA005, 4, 1, L(0)))
        io_ = eo + len(ifd(ex, eo, 0))
        ex[-1] = (0xA005, 4, 1, L(io_))
        e = ifd(ex, eo, 0) + ifd([(1, 2, 4, A("R98")), (2, 7, 4, b"0100")], io_, 0)
    else:
        e = ifd(ex, eo, 0)
    i1o = eo + len(e)
    a = ifd(i0, 8, i1o)
    i1 = [(0x0103, 3, 1, S(6)), (0x011A, 5, 1, R(350, 1)), (0x011B, 5, 1, R(350, 1)), (0x0128, 3, 1, S(2)),
          (0x0201, 4, 1, L(thumb_off - T)), (0x0202, 4, 1, L(len(thumb)))]
    b = ifd(i1, i1o, 0)
    t = b"II*\0" + L(8) + a + e + b
    body = b"Exif\0\0" + t
    pre = 2 + 4                              # SOI + marker + length
    body = body.ljust(thumb_off - pre, b"\0") + thumb
    body = body.ljust(app1_end - pre, b"\0")
    assert len(body) == app1_end - pre, (len(body), app1_end - pre)
    return b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body


def mpf(entries):
    """entries (attr,size,offset,dep1,dep2)"""
    e = b"".join(struct.pack("<IIIHH", *x) for x in entries)
    t = b"II*\0" + L(8)
    t += S(3) + struct.pack("<HHI4s", 0xB000, 7, 4, b"0100") + struct.pack("<HHII", 0xB001, 4, 1, len(entries))
    t += struct.pack("<HHII", 0xB002, 7, len(e), 8 + 2 + 36 + 4) + L(0) + e
    body = b"MPF\0" + t
    return b"\xff\xe2" + struct.pack(">H", len(body) + 2) + body


def m1(path, w=5184, h=3888, second=(1440, 1080), noise=18, q=88, cls=0x40010002, pad=32, tail=0, orient=1):
    """main picture ends directly before the second one (rounded up to pad bytes), as a camera writes it"""
    main = strip_app0(jpeg(pic(w, h, 1, noise), q))
    th = jpeg(pic(160, 120), 80, 1)
    app1 = exif(w, h, th, 0x4000, 0x6808, orient=orient)
    app2o = 0x6808
    if not second:
        d = b"\xff\xd8" + app1 + main
        open(path, "wb").write(d)
        print(os.path.basename(path), hex(len(d)), "no MPF, main ends", hex(len(d)))
        return d
    s2 = jpeg(pic(*second, 2, 10), 80)
    s2 += b"\0" * (-len(s2) % pad if tail is None else tail)
    n = 2 + len(app1) + len(mpf([(0, 0, 0, 0, 0)] * 2)) + len(main)
    so = (n + pad - 1) // pad * pad
    app2 = mpf([(0xA0030000, so, 0, 2, 0), (cls, len(s2), so - (app2o + 8), 0, 0)])
    d = (b"\xff\xd8" + app1 + app2 + main).ljust(so, b"\0") + s2
    open(path, "wb").write(d)
    print(os.path.basename(path), hex(len(d)), "app2 at", hex(d.find(b"MPF\0") - 4), "main ends", hex(n), "second at", hex(so), "len", hex(len(s2)))
    return d


def plain(path, w, h, make, model, q=85, noise=12, orient=1, thumb=True, sub=1):
    main = strip_app0(jpeg(pic(w, h, 3, noise), q, sub))
    th = jpeg(pic(160, 120), 80, 1)
    if thumb:
        d = b"\xff\xd8" + exif(w, h, th, 0x2000, 0x5000, make, model, orient) + main
    else:
        d = jpeg(pic(w, h, 3, noise), q, sub)
    open(path, "wb").write(d)
    print(os.path.basename(path), hex(len(d)))
    return d


def make(path):
    """the photo that tests/test_f2.py play shows on the camera; 9.5 MB, made once"""
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        q = path + ".%d" % os.getpid()
        m1(q, q=90, noise=21)
        os.replace(q, path)


if __name__ == "__main__":
    make(os.path.join(os.path.dirname(HERE), "work", "photos", "M1.JPG"))
