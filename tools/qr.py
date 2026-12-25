#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QR codes (byte mode, versions 1-6, levels L and M) without extra packages.

    python tools/qr.py TEXT OUT.png [SCALE]

encode(text, level) gives a list of rows of 0/1.  decode(matrix) reads such a
matrix back (format word, mask, error correction check, text); it is used by
the self test and shares only the module map with the encoder."""
import sys

# version: (size, alignment centre, {level: (ec words per block, [data words per block])})
SPEC = {
    1: (21, None, {"L": (7, [19]), "M": (10, [16])}),
    2: (25, 18, {"L": (10, [34]), "M": (16, [28])}),
    3: (29, 22, {"L": (15, [55]), "M": (26, [44])}),
    4: (33, 26, {"L": (20, [80]), "M": (18, [32, 32])}),
    5: (37, 30, {"L": (26, [108]), "M": (24, [43, 43])}),
    6: (41, 34, {"L": (18, [68, 68]), "M": (16, [27, 27, 27, 27])}),
}
LEVEL_BITS = {"L": 1, "M": 0}
EXP, LOG = [0] * 512, [0] * 256
x = 1
for i in range(255):
    EXP[i], LOG[x] = x, i
    x <<= 1
    if x & 256:
        x ^= 0x11D
for i in range(255, 512):
    EXP[i] = EXP[i - 255]


def mul(a, b):
    return EXP[LOG[a] + LOG[b]] if a and b else 0


def ec_words(data, n):
    g = [1]
    for i in range(n):
        h = g + [0]
        for j, c in enumerate(g):
            h[j + 1] ^= mul(c, EXP[i])
        g = h
    r = list(data) + [0] * n
    for i in range(len(data)):
        c = r[i]
        if c:
            for j in range(1, n + 1):
                r[i + j] ^= mul(g[j], c)
    return r[len(data):]


MASKS = [lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
         lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: r * c % 2 + r * c % 3 == 0,
         lambda r, c: (r * c % 2 + r * c % 3) % 2 == 0, lambda r, c: ((r + c) % 2 + r * c % 3) % 2 == 0]


def format_word(level, mask):
    d = LEVEL_BITS[level] << 3 | mask
    v = d << 10
    for i in range(4, -1, -1):
        if v >> (i + 10) & 1:
            v ^= 0x537 << i
    return (d << 10 | v) ^ 0x5412


def frame(version):
    """Fixed patterns: matrix with None where data go."""
    n, al, _ = SPEC[version]
    m = [[None] * n for _ in range(n)]
    for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= r0 + r < n and 0 <= c0 + c < n:
                    k = max(abs(r - 3), abs(c - 3))
                    m[r0 + r][c0 + c] = int(k in (0, 1, 3))
    if al:
        for r in range(-2, 3):
            for c in range(-2, 3):
                m[al + r][al + c] = int(max(abs(r), abs(c)) != 1)
    for i in range(8, n - 8):
        m[6][i] = m[i][6] = int(i % 2 == 0)
    for r, c in format_cells(n)[0] + format_cells(n)[1]:
        m[r][c] = 0
    m[n - 8][8] = 1
    return m


def format_cells(n):
    a = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(r, 8) for r in (7, 5, 4, 3, 2, 1, 0)]
    b = [(n - 1 - i, 8) for i in range(7)] + [(8, n - 8 + i) for i in range(8)]
    return a, b                                    # most significant bit first


def path(m):
    n = len(m)
    c, up = n - 1, True
    while c > 0:
        if c == 6:
            c -= 1
        for r in (range(n - 1, -1, -1) if up else range(n)):
            for k in (c, c - 1):
                if m[r][k] is None:
                    yield r, k
        c -= 2
        up = not up


def penalty(m):
    n, p = len(m), 0
    lines = m + [list(c) for c in zip(*m)]
    for l in lines:
        run = 1
        for i in range(1, n + 1):
            if i < n and l[i] == l[i - 1]:
                run += 1
            else:
                p += run - 2 if run >= 5 else 0
                run = 1
        s = "".join(map(str, l))
        for i in range(n - 10):
            p += 40 * (s[i:i + 11] in ("10111010000", "00001011101"))
    for r in range(n - 1):
        for c in range(n - 1):
            p += 3 * (m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1])
    dark = sum(map(sum, m)) * 100 / (n * n)
    return p + 10 * int(abs(dark - 50) // 5)


def encode(text, level="M"):
    raw = text.encode("utf-8")
    for v, (n, _, lv) in SPEC.items():
        ne, blocks = lv[level]
        if len(raw) + 2 <= sum(blocks):
            break
    else:
        raise ValueError("text too long")
    bits = "0100" + format(len(raw), "08b") + "".join(format(b, "08b") for b in raw)
    cap = sum(blocks) * 8
    bits += "0" * min(4, cap - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    while len(words) < sum(blocks):
        words += [0xEC, 0x11][:sum(blocks) - len(words)]
    db, i = [], 0
    for k in blocks:
        db.append(words[i:i + k])
        i += k
    eb = [ec_words(b, ne) for b in db]
    out = [b[i] for i in range(max(blocks)) for b in db if i < len(b)] + [b[i] for i in range(ne) for b in eb]
    stream = "".join(format(w, "08b") for w in out)
    base = frame(v)
    cells = list(path(base))
    stream += "0" * (len(cells) - len(stream))
    best = None
    for k, f in enumerate(MASKS):
        m = [row[:] for row in base]
        for (r, c), b in zip(cells, stream):
            m[r][c] = int(b) ^ int(f(r, c))
        w = format(format_word(level, k), "015b")
        for group in format_cells(n):
            for (r, c), b in zip(group, w):
                m[r][c] = int(b)
        m[n - 8][8] = 1
        q = penalty(m)
        if best is None or q < best[0]:
            best = (q, m)
    return best[1]


def decode(m):
    n = len(m)
    v = (n - 17) // 4
    words = {format_word(l, k): (l, k) for l in "LM" for k in range(8)}
    got = [int("".join(str(m[r][c]) for r, c in g), 2) for g in format_cells(n)]
    assert got[0] == got[1], "format words differ"
    level, mask = words[got[0]]
    ne, blocks = SPEC[v][2][level]
    bits = "".join(str(m[r][c] ^ int(MASKS[mask](r, c))) for r, c in path(frame(v)))
    seq = [int(bits[i:i + 8], 2) for i in range(0, 8 * (sum(blocks) + ne * len(blocks)), 8)]
    it = iter(seq)
    db = [[] for _ in blocks]
    for i in range(max(blocks)):
        for b, k in zip(db, blocks):
            if i < k:
                b.append(next(it))
    for _ in range(ne):
        for b in db:
            b.append(next(it))
    for b in db:                                   # all syndromes must be zero
        for i in range(ne):
            s = 0
            for w in b:
                s = mul(s, EXP[i]) ^ w
            assert s == 0, "error correction words wrong"
    data = "".join(format(w, "08b") for b, k in zip(db, blocks) for w in b[:k])
    assert data[:4] == "0100"
    ln = int(data[4:12], 2)
    return bytes(int(data[12 + 8 * i:20 + 8 * i], 2) for i in range(ln)).decode("utf-8")


def image(m, scale=8, quiet=4):
    from PIL import Image
    n = len(m)
    im = Image.new("L", (n + 2 * quiet, n + 2 * quiet), 255)
    for r in range(n):
        for c in range(n):
            im.putpixel((c + quiet, r + quiet), 0 if m[r][c] else 255)
    return im.resize((im.width * scale, im.height * scale), Image.NEAREST)


def selftest():
    # published worked example: "HELLO WORLD", version 1-M
    assert ec_words([32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17], 10) == [
        196, 35, 39, 119, 235, 215, 231, 226, 93, 23]
    # published format words
    assert format(format_word("L", 0), "015b") == "111011111000100" and format(format_word("M", 0), "015b") == "101010000010010"
    assert format(format_word("M", 5), "015b") == "100000011001110" and format(format_word("L", 7), "015b") == "110100101110110"
    for l in "LM":
        for k in (1, 14, 20, 33, 50, 61, 84):
            t = ("http://192.168.0.10/WIFI:T:WPA;S:YI-M1;P:12345678;;" * 3)[:k]
            assert decode(encode(t, l)) == t
    return True


if __name__ == "__main__":
    selftest()
    if len(sys.argv) > 2:
        mm = encode(sys.argv[1])
        assert decode(mm) == sys.argv[1]
        image(mm, int(sys.argv[3]) if len(sys.argv) > 3 else 8).save(sys.argv[2])
        print(sys.argv[2], "version", (len(mm) - 17) // 4, "modules", len(mm))
    else:
        print("self test ok")
