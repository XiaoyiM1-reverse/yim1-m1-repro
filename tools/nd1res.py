#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nd1res.py - fonts and menu strings of the YI M1 resource record (img/nd1.bin).

The format is described in notes/nd1_format.md.  Every editing function takes
the complete record as bytes and returns a new record of the same length with
both checksums refreshed.  Nothing here writes img/nd1.bin: save() refuses any
target inside img/.

Module use
  import nd1res as R
  d = R.load()                                   # reads img/nd1.bin
  R.strings(d, 'CHS')[100]                       # '鲜艳'
  R.missing(d, 'CHS', '胶片')                     # {style: characters without glyph}
  d2 = R.set_strings(d, 'CHS', {100: '...'})
  d2 = R.put_glyph(d, 'CHS', 1, '胶', h, w, px)   # px: h*w palette indices, row by row
  d2 = R.add_chars(d, 'CHS', '胶片', [1, 3], 'C:/Windows/Fonts/msyhl.ttc')
  d2, first = R.add_strings(d, {'CHS': ['...'], '*': ['...']})     # new ids, all languages
  R.render(d2, 'CHS', '...', 1).save('x.png')
  R.save(d2, 'work/nd1_new.bin')

Command line:  python tools/nd1res.py -h
"""
import argparse
import os
import struct
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.normpath(os.path.join(HERE, '..', 'img'))
DEFAULT = os.path.join(IMG, 'nd1.bin')

SIZE = 0x400E00          # length of the record, must never change
SEC = 0x200
TOPSUM = 0x1FC           # u32: sum of all other u32 words of the record
LDIR = 0x608             # 12 pairs (u32 start sector, u32 sector count)
LBASE = 0x3200           # the start sectors above count from here
NLANG = 12
NENT = 72                # directory entries of a language block
NSTYLE = 30              # styles 1..30, 1..7 are used
E_TEXT, E_MAP8, E_SJIS, E_SJIS2, E_CP = 0, 1, 31, 32, 33
E_GCNT, E_GSIZE, E_GLYPH = 63, 64, 65
E_IMG = (66, 67, 68)
E_SCNT, E_SSIZE, E_STR = 69, 70, 71
RAM_MAX = 0xAC400        # largest language block of the official firmware (CHS)
NO_TEXT = 0x8083         # string id the drawing code treats as "nothing"
SPACING = 1              # the firmware advances glyph width + 1

TRANSPARENT, OUTLINE, WHITE = 0x18, 0x26, 0xDB

Lang = namedtuple('Lang', 'index code off size')
Ent = namedtuple('Ent', 'off size cap')          # absolute offset, size, sector capacity
Glyph = namedtuple('Glyph', 'h w px type length')


class Nd1Error(Exception):
    pass


def _u16(d, o):
    return struct.unpack_from('<H', d, o)[0]


def _u32(d, o):
    return struct.unpack_from('<I', d, o)[0]


def _up(n):
    return (n + SEC - 1) // SEC


# ------------------------------------------------------------------ files
def load(path=DEFAULT):
    with open(path, 'rb') as f:
        d = f.read()
    if len(d) != SIZE:
        raise Nd1Error('%s: length %#x, expected %#x' % (path, len(d), SIZE))
    return d


def save(data, path):
    """Write an edited record.  Refuses img/nd1.bin and everything in img/."""
    if len(data) != SIZE:
        raise Nd1Error('record length %#x, must stay %#x' % (len(data), SIZE))
    bad = check(data)
    if bad:
        raise Nd1Error('not written, record is inconsistent: ' + '; '.join(bad))
    full = os.path.realpath(path)
    root = os.path.realpath(IMG)
    if os.path.normcase(full).startswith(os.path.normcase(root) + os.sep):
        raise Nd1Error('refusing to write into %s' % root)
    if os.path.exists(full) and os.path.exists(DEFAULT) and os.path.samefile(full, DEFAULT):
        raise Nd1Error('refusing to overwrite the original record')
    with open(full, 'wb') as f:
        f.write(data)
    return full


# ------------------------------------------------------------------ structure
def languages(data):
    out = []
    for i in range(NLANG):
        start, count = struct.unpack_from('<II', data, LDIR + 8 * i)
        off = LBASE + start * SEC
        size, first = struct.unpack_from('<II', data, off + 8)
        text = data[off + 0x400 + first * SEC:][:size]
        p = text.find(b'LANG=')
        out.append(Lang(i, text[p + 5:p + 8].decode('ascii') if p >= 0 else '???', off, count * SEC))
    return out


def lang(data, which):
    if isinstance(which, Lang):
        return which
    for L in languages(data):
        if which == L.index or str(which).upper() == L.code:
            return L
    raise Nd1Error('no language %r' % (which,))


def _starts(data, L):
    return [_u32(data, L.off + 12 + 8 * k) for k in range(NENT)]


def entry(data, L, k):
    """Offset, size and sector capacity (up to the next entry) of a directory entry."""
    st = _starts(data, L)
    end = min([x for x in st if x > st[k]] + [L.size // SEC - 2])
    return Ent(L.off + 0x400 + st[k] * SEC, _u32(data, L.off + 8 + 8 * k), (end - st[k]) * SEC)


def _raw(data, L, k):
    e = entry(data, L, k)
    return data[e.off:e.off + e.size]


def glyph_count(data, L):
    return _u32(data, entry(data, lang(data, L), E_GCNT).off)


# ------------------------------------------------------------------ checksums
def lang_sum(data, L):
    """Byte sum of the block without the field itself (firmware 0x2E528)."""
    n = 0x400 + _u16(data, L.off + 6) * SEC
    b = data[L.off:L.off + n]
    return (sum(b) - sum(b[0x3FC:0x400])) & 0xFFFFFFFF


def top_sum(data):
    """u32 sum of the record without the field itself (firmware 0x2E84C)."""
    return (sum(struct.unpack('<%dI' % (len(data) // 4), data)) - _u32(data, TOPSUM)) & 0xFFFFFFFF


def fix_checksums(data):
    d = bytearray(data)
    for L in languages(data):
        struct.pack_into('<I', d, L.off + 0x3FC, lang_sum(d, L))
    struct.pack_into('<I', d, TOPSUM, top_sum(bytes(d)))
    return bytes(d)


def check(data):
    """List of problems; empty when the record is consistent."""
    bad = []
    if len(data) != SIZE:
        return ['length %#x' % len(data)]
    if data[:4] != b'\x31\x30\x99\x99':
        bad.append('magic')
    if _u32(data, TOPSUM) != top_sum(data):
        bad.append('top checksum')
    for L in languages(data):
        if _u32(data, L.off + 0x3FC) != lang_sum(data, L):
            bad.append(L.code + ' checksum')
        if L.size > RAM_MAX:
            bad.append(L.code + ' block larger than the RAM area known to be safe')
        for k in range(NENT):
            e = entry(data, L, k)
            if e.size > e.cap:
                bad.append('%s entry %d overflows' % (L.code, k))
    return bad


# ------------------------------------------------------------------ glyph codec
def _rle_dec(b, n):
    out = bytearray()
    i = 0
    while i < len(b) and len(out) < n:
        c = b[i]
        i += 1
        if c & 0x80:
            out += b[i:i + 1] * (c & 0x7F)
            i += 1
        else:
            out += b[i:i + c]
            i += c
    if len(out) != n:
        raise Nd1Error('glyph data gives %d pixels, expected %d' % (len(out), n))
    return bytes(out)


def _rle_orig(px):
    """Same decisions as the vendor's encoder (reproduces all 10374 glyph records)."""
    out = bytearray()
    lit = bytearray()

    def flush():
        while lit:
            k = lit[:127]
            out.append(len(k))
            out.extend(k)
            del lit[:127]
    i, n = 0, len(px)
    while i < n:
        j = i
        while j < n and px[j] == px[i] and j - i < 127:
            j += 1
        r = j - i
        if r >= 3 or (r == 2 and not lit and j == n):
            flush()
            out.append(0x80 | r)
            out.append(px[i])
        else:
            lit.extend(px[i:j])
        i = j
    flush()
    return bytes(out)


def _rle_small(px):
    """Shorter coding with the same two token types (runs/literals of 1..127)."""
    runs = []
    for v in px:
        if runs and runs[-1][0] == v and runs[-1][1] < 127:
            runs[-1][1] += 1
        else:
            runs.append([v, 1])
    INF = 1 << 30
    cost = [(0, INF)]                     # (best ending in a run, best ending in a literal)
    back = []
    for v, r in runs:
        a, b = cost[-1]
        run = min(a, b) + 2
        lit_new, lit_ext = a + 1 + r, b + r
        lit = min(lit_new, lit_ext)
        back.append((0 if a <= b else 1, 0 if lit_new <= lit_ext else 1))
        cost.append((run, lit))
    state = 0 if cost[-1][0] <= cost[-1][1] else 1
    kinds = []
    for prev in reversed(back):
        kinds.append(state)
        state = prev[state]
    kinds.reverse()
    out = bytearray()
    lit = bytearray()
    for (v, r), kind in list(zip(runs, kinds)) + [((0, 0), 0)]:
        if kind == 1:
            lit.extend([v] * r)
            continue
        while lit:
            k = lit[:127]
            out.append(len(k))
            out.extend(k)
            del lit[:127]
        if r:
            out += bytes((0x80 | r, v))
    return bytes(out)


def _transpose(px, h, w):
    return bytes(px[y * w + x] for x in range(w) for y in range(h))


def encode_glyph(h, w, px, small=False):
    """Glyph record for h*w palette indices given row by row."""
    px = bytes(px)
    if not (1 <= h <= 255 and 1 <= w <= 255 and len(px) == h * w):
        raise Nd1Error('bad glyph size %dx%d (%d pixels)' % (w, h, len(px)))
    enc = _rle_orig
    if small:
        def enc(p):
            return min(_rle_orig(p), _rle_small(p), key=len)
    row, col = enc(px), enc(_transpose(px, h, w))
    typ, body = (0x81, col) if len(col) < len(row) else (0x80, row)
    n = 5 + len(body)
    if n > 0xFFFF:
        raise Nd1Error('glyph too large')
    rec = bytes((typ, n >> 8, n & 255, h, w)) + body
    return rec + b'\0' * (-len(rec) % 4)


def decode_glyph(data, off=0):
    typ = data[off]
    if typ not in (0x80, 0x81):
        raise Nd1Error('glyph type %#x at %#x' % (typ, off))
    n = data[off + 1] << 8 | data[off + 2]
    h, w = data[off + 3], data[off + 4]
    px = _rle_dec(data[off + 5:off + n], h * w)
    if typ == 0x81:
        px = bytes(px[x * h + y] for y in range(h) for x in range(w))
    return Glyph(h, w, px, typ, n)


# ------------------------------------------------------------------ fonts
def codepoints(data, L, style):
    """codepoint[slot] of one style; 0 = the slot belongs to another style."""
    L = lang(data, L)
    n = glyph_count(data, L)
    return struct.unpack_from('<%dI' % n, data, entry(data, L, E_CP + style - 1).off)


def fonts(data, L):
    """{style: {character: slot}} for the styles that hold glyphs."""
    out = {}
    for s in range(1, NSTYLE + 1):
        m = {}
        for i, c in enumerate(codepoints(data, L, s)):
            if c and chr(c) not in m:          # the firmware takes the first match
                m[chr(c)] = i
        if m:
            out[s] = m
    return out


def glyph(data, L, slot):
    L = lang(data, L)
    if not 0 <= slot < glyph_count(data, L):
        raise Nd1Error('no glyph slot %d' % slot)
    base = entry(data, L, E_GLYPH).off
    return decode_glyph(data, base + _u32(data, base + 4 * slot))


def missing(data, L, text, styles=None):
    """{style: characters of text that this style has no glyph for}"""
    f = fonts(data, L)
    want = []
    for c in text:
        if c not in want and c not in '\r\n':
            want.append(c)
    return {s: ''.join(c for c in want if c not in f[s]) for s in (styles or f)}


def _text_slots(data, L, text, style, f=None):
    f = f or fonts(data, L)
    if style not in f:
        raise Nd1Error('style %d is empty' % style)
    lines = [[]]
    for c in text.replace('\r\n', '\n'):
        if c == '\n':
            lines.append([])
        else:
            lines[-1].append(f[style].get(c, 0))     # missing: the firmware draws slot 0 (blank)
    return lines


def measure(data, L, text, style, spacing=SPACING):
    """(width, height) in pixels; the width equals what firmware 0x14D71C returns."""
    w = h = 0
    for line in _text_slots(data, L, text, style):
        g = [glyph(data, L, s) for s in line]
        w = max(w, sum(x.w + spacing for x in g))
        h += max([x.h for x in g] or [0])
    return w, h


# ------------------------------------------------------------------ strings
def strings(data, L):
    """{id: text}; ids run from 0, line breaks are CR LF."""
    L = lang(data, L)
    e = entry(data, L, E_STR)
    n = _u32(data, entry(data, L, E_SCNT).off)
    out = {}
    for i in range(n):
        p = q = e.off + _u32(data, e.off + 4 * i)
        while data[q:q + 2] != b'\0\0':
            q += 2
            if q >= e.off + e.size:
                raise Nd1Error('%s string %d is not terminated' % (L.code, i))
        out[i] = data[p:q].decode('utf-16-be')
    return out


def _pack_strings(items):
    off = 4 * len(items)
    table, body = [], bytearray()
    for s in items:
        if '\0' in s:
            raise Nd1Error('NUL inside a string')
        table.append(off + len(body))
        b = s.encode('utf-16-be') + b'\0\0'
        body += b + b'\0' * (-len(b) % 4)
    return struct.pack('<%dI' % len(table), *table) + bytes(body), len(body)


def set_strings(data, L, changes, styles=None, force=False):
    """Replace strings by id.  The whole table is packed again, so a new text may
    be longer than the old one.

    A text is refused when a character has no glyph (the camera would leave a gap).
    Checked are the given styles, or without them every style that has all
    characters of the old text; force=True switches the check off.
    """
    L = lang(data, L)
    cur = strings(data, L)
    f = fonts(data, L)
    for i, new in changes.items():
        if i not in cur:
            raise Nd1Error('no string id %r' % (i,))
        if not force and new != cur[i]:
            check_in = styles or [s for s, m in f.items() if all(c in m or c in '\r\n' for c in cur[i])]
            for s in check_in:
                lack = ''.join(sorted({c for c in new if c not in f.get(s, {}) and c not in '\r\n'}))
                if lack:
                    raise Nd1Error('id %d: style %d has no glyph for %s' % (i, s, lack))
        cur[i] = new
    return _store_strings(data, L, [cur[i] for i in sorted(cur)])


def _store_strings(data, L, items):
    blob, body = _pack_strings(items)
    ents = contents(data, L)
    ents[E_SCNT] = struct.pack('<I', len(items))
    ents[E_SSIZE] = struct.pack('<I', body)
    ents[E_STR] = blob
    return _store(data, L, ents)


def add_strings(data, texts):
    """Append strings with new ids to every language, so that an id is valid
    whatever language is selected.  texts: {code: [text, ...]}; the key '*' serves
    all languages that are not listed.  Returns (record, first new id)."""
    first = None
    for L in languages(data):
        new = texts.get(L.code, texts.get('*'))
        if new is None:
            raise Nd1Error('no texts for ' + L.code)
        if first is None:
            n = len(new)
            first = len(strings(data, L))
        cur = strings(data, L)
        if len(new) != n or len(cur) != first:
            raise Nd1Error('%s: the number of strings must be the same in all languages' % L.code)
        data = _store_strings(data, L, [cur[i] for i in sorted(cur)] + list(new))
    return data, first


# ------------------------------------------------------------------ writing
# Entries that may share sectors when their bytes are equal: the 8-bit maps and
# character tables of styles 8..30 (all zero) and the two double-byte maps.  The
# firmware only reads them, through the start sector of each entry.
SHARED = set(range(E_MAP8 + 7, E_MAP8 + 30)) | {E_SJIS, E_SJIS2} | set(range(E_CP + 7, E_CP + 30))


def contents(data, L):
    """The 72 entries of a block as a list of bytes."""
    L = lang(data, L)
    return [_raw(data, L, k) for k in range(NENT)]


def _plan(L, ents, starts):
    """Start sectors for the entries: the present ones when everything fits,
    otherwise a new sequential layout with the SHARED entries stored once."""
    total = L.size // SEC - 2
    ok = True
    for k, b in enumerate(ents):
        end = min([x for x in starts if x > starts[k]] + [total])
        ok = ok and _up(len(b)) <= end - starts[k]
        ok = ok and all(ents[j] == b for j in range(k) if starts[j] == starts[k])
    if ok:
        return starts, total
    out, seen, pos = [], {}, 0
    for k, b in enumerate(ents):
        if k in SHARED and b in seen:
            out.append(seen[b])
            continue
        if k in SHARED:
            seen[b] = pos
        out.append(pos)
        pos += _up(len(b))
    return out, pos


def _store(data, L, ents):
    """Write the 72 entries back.  The block keeps its place and its size."""
    L = lang(data, L)
    total = L.size // SEC - 2
    starts, used = _plan(L, ents, _starts(data, L))
    if used > total:
        raise Nd1Error('%s: %d sectors needed, the block has %d' % (L.code, used, total))
    if starts[E_TEXT] != 0:
        raise Nd1Error('the LANG= text must stay in the first sector')
    head, body = bytearray(data[L.off:L.off + 0x400]), bytearray(total * SEC)
    for k, b in enumerate(ents):
        struct.pack_into('<II', head, 8 + 8 * k, len(b), starts[k])
        body[starts[k] * SEC:starts[k] * SEC + len(b)] = b
    return fix_checksums(data[:L.off] + bytes(head) + bytes(body) + data[L.off + L.size:])


def room(data, L):
    """Free bytes of a block: (behind the glyph data, behind the strings, in whole
    sectors once the block is laid out again with shared empty tables)."""
    L = lang(data, L)
    ents = contents(data, L)
    g, t = entry(data, L, E_GLYPH), entry(data, L, E_STR)
    used = _plan(L, ents, [0] * NENT)[1]
    return g.cap - g.size, t.cap - t.size, L.size - 0x400 - used * SEC


def _records(data, L):
    """Raw glyph records of all slots, padding included."""
    e = entry(data, L, E_GLYPH)
    out = []
    for i in range(glyph_count(data, L)):
        p = e.off + _u32(data, e.off + 4 * i)
        n = data[p + 1] << 8 | data[p + 2]
        out.append(data[p:p + (n + 3 & ~3)])
    return out


def _pack_records(recs, share=False):
    off, table, body, seen = 4 * len(recs), [], bytearray(), {}
    for r in recs:
        if share and r in seen:
            table.append(seen[r])
            continue
        seen[r] = off + len(body)
        table.append(off + len(body))
        body += r
    return struct.pack('<%dI' % len(table), *table) + bytes(body), len(body)


def recompress(data, L):
    """Code all glyphs of a language again with the shorter token choice and store
    equal records once.  Pixels do not change; the freed room can take new glyphs."""
    L = lang(data, L)
    recs = []
    for r in _records(data, L):
        g = decode_glyph(r)
        n = encode_glyph(g.h, g.w, g.px, small=True)
        recs.append(n if len(n) < len(r) else r)
    return _store_records(data, L, recs, share=True)


def _store_records(data, L, recs, share=False, tables=None, maps=None):
    blob, body = _pack_records(recs, share)
    ents = contents(data, L)
    ents[E_GCNT] = struct.pack('<I', len(recs))
    ents[E_GSIZE] = struct.pack('<I', body)
    ents[E_GLYPH] = blob
    for i in range(NSTYLE):
        if tables:
            ents[E_CP + i] = struct.pack('<%dI' % len(tables[i]), *tables[i])
        if maps:
            ents[E_MAP8 + i] = struct.pack('<256H', *maps[i])
    return _store(data, L, ents)


def unused_slots(data, L):
    """[(style, character, slot, record bytes)] of glyphs that no string of the
    language needs.  Only characters above U+00FF are listed: lower ones can come
    from program text (numbers, file names) through the 8-bit maps."""
    L = lang(data, L)
    used = set(''.join(strings(data, L).values()))
    recs = _records(data, L)
    out = []
    for s, m in fonts(data, L).items():
        for c, i in m.items():
            if ord(c) > 0xFF and c not in used:
                out.append((s, c, i, len(recs[i])))
    return out


def put_glyph(data, L, style, ch, h, w, px, slot=None):
    """Give character ch a bitmap in one style.

    ch already in the style -> its bitmap is replaced
    slot given              -> that slot (of the same style, not needed by a string) is taken over
    otherwise               -> a new slot is appended
    """
    L = lang(data, L)
    cp = ord(ch)
    if not 1 <= style <= NSTYLE or style not in fonts(data, L):
        raise Nd1Error('style %r is not in use' % (style,))
    if not 0x20 < cp <= 0xFFFF:
        raise Nd1Error('unsupported character U+%04X' % cp)
    recs = _records(data, L)
    tables = [list(codepoints(data, L, s)) for s in range(1, NSTYLE + 1)]
    maps = [list(struct.unpack('<256H', _raw(data, L, E_MAP8 + i))) for i in range(NSTYLE)]
    mine = tables[style - 1]
    rec = encode_glyph(h, w, px, small=True)
    if cp in mine:
        at = mine.index(cp)
        if slot is not None and slot != at:
            raise Nd1Error('%s already has slot %d in style %d' % (ch, at, style))
        recs[at] = rec
    elif slot is not None:
        if not 0 <= slot < len(mine) or not mine[slot]:
            raise Nd1Error('slot %r does not belong to style %d' % (slot, style))
        old = chr(mine[slot])
        if ord(old) < 0x100:
            raise Nd1Error('slot %d holds %r, which the 8-bit map uses' % (slot, old))
        if old in ''.join(strings(data, L).values()):
            raise Nd1Error('slot %d holds %s, which a string needs' % (slot, old))
        at = slot
        mine[at], recs[at] = cp, rec
    else:
        at = len(recs)
        for t in tables:
            t.append(0)
        mine[at] = cp
        recs.append(rec)
    if cp < 0x100:
        maps[style - 1][cp] = at
    return _store_records(data, L, recs, len(set(recs)) < len(recs), tables, maps)


# Colours of the text styles: strokes, blended into the dark outline.
INK = {1: 0xFFFFFF, 2: 0xFFFFFF, 3: 0x787878, 4: 0x787878, 5: 0xD02548, 6: 0xFFFFFF, 7: 0xFFFFFF}


def draw_glyph(data, L, style, ch, font, index=0):
    """Bitmap (h, w, px) of ch in the look of a style, drawn from an outline font.

    Size, position and outline rule were fitted to the Chinese glyphs of the camera;
    Microsoft YaHei Light (msyhl.ttc) comes closest.  Only colours that the style
    already uses are taken."""
    from PIL import Image, ImageDraw, ImageFont
    L = lang(data, L)
    have = fonts(data, L)[style]
    hs = [glyph(data, L, i).h for c, i in have.items() if c.isalnum()]
    n, k = max(set(hs), key=hs.count), 8
    if not os.path.isfile(font):
        raise Nd1Error('找不到画新字用的字体 %s 。用环境变量 M1_FONT 指定一个中文字体文件，例如 $env:M1_FONT = "C:/Windows/Fonts/msyh.ttc"' % font)
    ft = ImageFont.truetype(font, n * k, index=index)
    if bytes(ft.getmask(ch)) == bytes(ft.getmask('\uffff')):          # the box that stands for a letter the font does not have
        raise Nd1Error('电脑字体 %s 里没有“%s”这个字，换一个字，或者用环境变量 M1_FONT 指定别的字体' % (font, ch))
    w = n if ord(ch) >= 0x2E80 else max(1, round(ft.getlength(ch) / k))
    im = Image.new('L', (w * k, n * k), 0)
    ImageDraw.Draw(im).text((-k // 4, round(0.829 * n * k)), ch, font=ft, fill=255, anchor='ls')
    im = im.resize((w, n), Image.BOX)
    cov = [v / 255 for v in im.tobytes()]
    if not any(cov):
        raise Nd1Error('the font has no picture for %r' % ch)
    pal = palette()
    used = {v for i in have.values() for v in glyph(data, L, i).px} - {TRANSPARENT}
    ink = [INK[style] >> s & 255 for s in (16, 8, 0)]
    dark = pal[OUTLINE][:3]

    def at(y, x):
        return cov[y * w + x] if 0 <= y < n and 0 <= x < w else 0
    px = bytearray()
    for y in range(n):
        for x in range(w):
            c = at(y, x)
            if c > 0.03:
                want = [d + (i - d) * c for i, d in zip(ink, dark)]
                px.append(min(sorted(used), key=lambda v: sum((a - b) ** 2 for a, b in zip(pal[v], want))))
                continue
            near = max(at(y - 1, x), at(y + 1, x), at(y, x - 1), at(y, x + 1))
            diag = max(at(y - 1, x - 1), at(y - 1, x + 1), at(y + 1, x - 1), at(y + 1, x + 1))
            px.append(OUTLINE if near > 0.65 or diag > 0.9 else TRANSPARENT)
    return n, w, bytes(px)


def add_chars(data, L, text, styles, font, index=0):
    """Add every character of text that a style lacks, drawn with draw_glyph()."""
    L = lang(data, L)
    for s, lack in missing(data, L, text, styles).items():
        for c in lack:
            data = put_glyph(data, L, s, c, *draw_glyph(data, L, s, c, font, index))
    return data


# ------------------------------------------------------------------ full rebuild (proof)
def parse_block(data, L):
    """Decode a language block completely into plain values."""
    L = lang(data, L)
    n = glyph_count(data, L)
    return {
        'head': data[L.off:L.off + 6],
        'text': _raw(data, L, E_TEXT).decode('ascii'),
        'map8': [struct.unpack('<256H', _raw(data, L, E_MAP8 + s)) for s in range(NSTYLE)],
        'sjis': [struct.unpack('<%dH' % (entry(data, L, k).size // 2), _raw(data, L, k)) for k in (E_SJIS, E_SJIS2)],
        'cp': [codepoints(data, L, s) for s in range(1, NSTYLE + 1)],
        'glyphs': [glyph(data, L, i)[:3] for i in range(n)],
        'images': [_u32(data, entry(data, L, k).off) for k in E_IMG],
        'strings': [t for _, t in sorted(strings(data, L).items())],
    }


def build_block(m):
    """Language block from the values of parse_block()."""
    gl, gsize = _pack_records([encode_glyph(*g) for g in m['glyphs']])
    st, ssize = _pack_strings(m['strings'])
    one = struct.Struct('<I').pack
    ents = [m['text'].encode('ascii')]
    ents += [struct.pack('<256H', *t) for t in m['map8']]
    ents += [struct.pack('<%dH' % len(t), *t) for t in m['sjis']]
    ents += [struct.pack('<%dI' % len(t), *t) for t in m['cp']]
    ents += [one(len(m['glyphs'])), one(gsize), gl]
    ents += [one(v) for v in m['images']]
    ents += [one(len(m['strings'])), one(ssize), st]
    assert len(ents) == NENT
    head, body, sec = bytearray(0x400), bytearray(), 0
    for k, b in enumerate(ents):
        struct.pack_into('<II', head, 8 + 8 * k, len(b), sec)
        body += b + b'\0' * (-len(b) % SEC)
        sec += _up(len(b))
    head[:6] = m['head']
    struct.pack_into('<H', head, 6, sec)
    struct.pack_into('<I', head, 0x3FC, (sum(head) + sum(body)) & 0xFFFFFFFF)
    return bytes(head + body)


def rebuild(data):
    """Decode and encode every language again; returns the resulting record."""
    d = bytearray(data)
    for L in languages(data):
        b = build_block(parse_block(data, L))
        if len(b) != L.size:
            raise Nd1Error('%s: rebuilt block has %#x bytes, expected %#x' % (L.code, len(b), L.size))
        d[L.off:L.off + L.size] = b
    struct.pack_into('<I', d, TOPSUM, top_sum(bytes(d)))
    return bytes(d)


# ------------------------------------------------------------------ pictures
# RGBA of the palette indices the fonts use, from the palette at VA 0x54E234
# (hardware index = palette entry + 0x14, firmware 0x5270C).
_FONT_PAL = {
    0x18: 'ffffff00', 0x26: '1e1e1eff', 0x57: '000000ff', 0xC9: '787878ff', 0xD4: 'd02548ff',
    0xD5: 'd5d5d5ff', 0xD9: 'fefefeff', 0xDB: 'ffffffff'}


def palette():
    """256 RGBA tuples; read from img/rodata.bin when present."""
    pal = [(255, 0, 255, 255)] * 256
    path = os.path.join(IMG, 'rodata.bin')
    if os.path.exists(path):
        with open(path, 'rb') as f:
            f.seek(0x54E234 - 0x43F800)
            b = f.read(0xEC * 4)
        for k in range(0xEC):
            pal[0x14 + k] = tuple(b[4 * k:4 * k + 4])
    else:
        for k, v in _FONT_PAL.items():
            pal[k] = tuple(bytes.fromhex(v))
    return pal


def render(data, L, text, style, bg=(70, 90, 110), spacing=SPACING, pad=2):
    """Pillow image of a text, drawn with the camera's glyphs and palette."""
    from PIL import Image
    pal = palette()
    L = lang(data, L)
    lines = [[glyph(data, L, s) for s in line] for line in _text_slots(data, L, text, style)]
    width = max(sum(g.w + spacing for g in x) for x in lines)
    heights = [max([g.h for g in x] or [0]) for x in lines]
    im = Image.new('RGB', (max(1, width) + 2 * pad, max(1, sum(heights)) + 2 * pad), bg)
    pix = im.load()
    y0 = pad
    for line, lh in zip(lines, heights):
        x0 = pad
        for g in line:
            for y in range(g.h):
                for x in range(g.w):
                    r, gr, b, a = pal[g.px[y * g.w + x]]
                    if a:
                        o = pix[x0 + x, y0 + y]
                        pix[x0 + x, y0 + y] = tuple((c * a + p * (255 - a)) // 255 for c, p in zip((r, gr, b), o))
            x0 += g.w + spacing
        y0 += lh
    return im


# ------------------------------------------------------------------ command line
def _esc(s):
    return s.replace('\r', '\\r').replace('\n', '\\n')


def _unesc(s):
    return s.replace('\\r', '\r').replace('\\n', '\n')


def main(argv=None):
    sys.stdout.reconfigure(errors='replace')
    ap = argparse.ArgumentParser(description='YI M1 resource record: fonts and menu strings')
    ap.add_argument('-i', '--input', default=DEFAULT, help='record to read (default img/nd1.bin)')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('langs', help='list the languages')
    p = sub.add_parser('strings', help='list strings with ids')
    p.add_argument('lang', help='code, or ALL for a table')
    p.add_argument('--find')
    p = sub.add_parser('chars', help='list the characters of the fonts')
    p.add_argument('lang')
    p.add_argument('--style', type=int)
    p = sub.add_parser('has', help='which characters of TEXT have a glyph')
    p.add_argument('lang')
    p.add_argument('text')
    p = sub.add_parser('render', help='draw TEXT to a PNG')
    p.add_argument('lang')
    p.add_argument('text')
    p.add_argument('--style', type=int, default=1)
    p.add_argument('--scale', type=int, default=1)
    p.add_argument('-o', '--output', required=True)
    p = sub.add_parser('set', help='replace strings, ID=TEXT ...')
    p.add_argument('lang')
    p.add_argument('pairs', nargs='+')
    p.add_argument('--styles', help='styles the text is drawn with, e.g. 1,3 for button labels')
    p.add_argument('--force', action='store_true', help='allow characters without a glyph')
    p.add_argument('-o', '--output', required=True)
    p = sub.add_parser('glyph', help='replace or add a glyph from a PNG of palette indices (mode L or P)')
    p.add_argument('lang')
    p.add_argument('style', type=int)
    p.add_argument('char')
    p.add_argument('png')
    p.add_argument('--slot', type=int, help='take over this unused slot')
    p.add_argument('-o', '--output', required=True)
    p = sub.add_parser('addchars', help='add the characters of TEXT that are missing, drawn from a font file')
    p.add_argument('lang')
    p.add_argument('text')
    p.add_argument('--styles', default='1,3', help='default 1,3 (button label, normal and disabled)')
    p.add_argument('--font', required=True, help='for example C:/Windows/Fonts/msyhl.ttc')
    p.add_argument('-o', '--output', required=True)
    p = sub.add_parser('addstr', help='append one string with a new id, CODE=TEXT ... *=TEXT')
    p.add_argument('pairs', nargs='+')
    p.add_argument('-o', '--output', required=True)
    p = sub.add_parser('unused', help='glyphs no string of the language needs')
    p.add_argument('lang')
    p = sub.add_parser('recompress', help='make room for glyphs without changing a pixel')
    p.add_argument('lang')
    p.add_argument('-o', '--output', required=True)
    sub.add_parser('check', help='checksums and rebuild test')
    a = ap.parse_args(argv)
    d = load(a.input)

    if a.cmd == 'langs':
        print('idx code  offset    size     glyphs strings | free bytes: glyph data, strings, after a new layout')
        for L in languages(d):
            print('%3d %s   %#08x  %#07x  %5d  %5d  | %d, %d, %d' % (
                (L.index, L.code, L.off, L.size, glyph_count(d, L), len(strings(d, L))) + room(d, L)))
    elif a.cmd == 'strings':
        cols = languages(d) if a.lang.upper() == 'ALL' else [lang(d, a.lang)]
        t = [strings(d, L) for L in cols]
        if len(cols) > 1:
            print('id\thex\t' + '\t'.join(L.code for L in cols))
        for i in sorted(t[0]):
            row = [_esc(x.get(i, '')) for x in t]
            if a.find is None or any(a.find.lower() in r.lower() for r in row):
                print('%d\t0x%03x\t%s' % (i, i, '\t'.join(row)))
    elif a.cmd == 'chars':
        for s, m in fonts(d, a.lang).items():
            if a.style in (None, s):
                hs = [glyph(d, a.lang, i).h for i in m.values()]
                print('style %d: %d characters, usual height %d\n%s' % (
                    s, len(m), max(set(hs), key=hs.count), ''.join(sorted(m))))
    elif a.cmd == 'has':
        for s, m in missing(d, a.lang, a.text).items():
            have = ''.join(c for c in a.text if c not in m)
            print('style %d  present: %s   missing: %s' % (s, have or '-', m or '-'))
    elif a.cmd == 'render':
        im = render(d, a.lang, _unesc(a.text), a.style)
        if a.scale > 1:
            im = im.resize((im.width * a.scale, im.height * a.scale), 0)
        im.save(a.output)
        lack = missing(d, a.lang, _unesc(a.text), [a.style])[a.style]
        print('%s  text %dx%d%s' % ((a.output,) + measure(d, a.lang, _unesc(a.text), a.style)
                                    + (('  MISSING ' + lack) if lack else '',)))
    elif a.cmd == 'set':
        ch = {}
        for p in a.pairs:
            k, _, v = p.partition('=')
            ch[int(k, 0)] = _unesc(v)
        n = set_strings(d, a.lang, ch, a.styles and [int(x) for x in a.styles.split(',')], a.force)
        print('written', save(n, a.output), 'free bytes %s' % (room(n, a.lang),))
    elif a.cmd == 'glyph':
        from PIL import Image
        im = Image.open(a.png)
        if im.mode not in ('L', 'P'):
            raise Nd1Error('PNG must hold palette indices (mode L or P), got ' + im.mode)
        n = put_glyph(d, a.lang, a.style, a.char, im.height, im.width, im.tobytes(), a.slot)
        print('written', save(n, a.output), 'free bytes %s' % (room(n, a.lang),))
    elif a.cmd == 'addchars':
        n = add_chars(d, a.lang, a.text, [int(x) for x in a.styles.split(',')], a.font)
        print('written', save(n, a.output), 'glyphs %d -> %d, free bytes %s' % (
            glyph_count(d, a.lang), glyph_count(n, a.lang), room(n, a.lang)))
    elif a.cmd == 'addstr':
        n, first = add_strings(d, {k: [_unesc(v)] for k, _, v in (p.partition('=') for p in a.pairs)})
        print('written', save(n, a.output), 'new id %d = 0x%x' % (first, first))
    elif a.cmd == 'unused':
        u = unused_slots(d, a.lang)
        for s, c, i, n in u:
            print('style %d  %s  slot %d  %d bytes' % (s, c, i, n))
        print('%d glyphs, %d bytes' % (len(u), sum(x[3] for x in u)))
    elif a.cmd == 'recompress':
        n = recompress(d, a.lang)
        print('written', save(n, a.output), 'free bytes %s' % (room(n, a.lang),))
    elif a.cmd == 'check':
        bad = check(d)
        print('checksums:', 'ok' if not bad else bad)
        r = rebuild(d)
        for L in languages(d):
            print(L.code, 'rebuild', 'identical' if r[L.off:L.off + L.size] == d[L.off:L.off + L.size] else 'DIFFERENT')
        print('whole record:', 'identical' if r == d else 'DIFFERENT')
        return 0 if not bad and r == d else 1
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Nd1Error as x:
        sys.exit('nd1res: %s' % x)
