/* Live Photo files: a QuickTime movie built in memory, and the matching mark for the JPEG.
 *
 * File layout: ftyp, wide, mdat (pictures, then the 9 byte metadata sample), moov.  The atoms follow what AVFoundation
 * writes: one H.264 track, the still-image-time track, and the content identifier in a "meta" atom of moov. */
#include "livefile.h"
#include "stilltrak.h"

static u8 *w8(u8 *p, u32 v) { *p = (u8)v; return p + 1; }
static u8 *w16(u8 *p, u32 v) { return w8(w8(p, v >> 8), v); }
static u8 *w32(u8 *p, u32 v) { return w16(w16(p, v >> 16), v); }
static u8 *tag(u8 *p, const char *s) { s32 i; for (i = 0; i < 4; i++) p[i] = (u8)s[i]; return p + 4; }
static u8 *copy(u8 *p, const u8 *s, u32 n) { while (n--) *p++ = *s++; return p; }
static u8 *zero(u8 *p, u32 n) { while (n--) *p++ = 0; return p; }
static u8 *begin(u8 *p, const char *s) { return tag(w32(p, 0), s); }
static void end(u8 *at, u8 *p) { w32(at, (u32)(p - at)); }

void live_open(live_mov *m, u8 *buf, u32 cap, s32 w, s32 h, s32 qp)
{
    u8 *p = buf;
    m->buf = buf;
    m->end = buf + cap;
    m->w = w;
    m->h = h;
    m->qp = qp;
    m->n = 0;
    p = tag(w32(p, 20), "ftyp");
    p = tag(w32(tag(p, "qt  "), 0x200), "qt  ");
    p = tag(w32(p, 8), "wide");
    m->p = begin(p, "mdat");                             /* the size follows in live_close */
}

s32 live_add(live_mov *m, h264_enc *e, const h264_pic *pic)
{
    u8 *q;
    if (m->n >= LIVE_MAX_FRAMES || m->end - m->p < 4096)
        return 0;
    q = h264_frame(e, pic, m->p, m->end - 2048, m->w, m->h, m->qp, (u32)m->n);
    if (!q)
        return 0;
    m->size[m->n++] = (u32)(q - m->p);
    m->p = q;
    return 1;
}

static u8 *matrix(u8 *p)
{
    p = zero(w32(p, 0x10000), 12);
    p = zero(w32(p, 0x10000), 12);
    return w32(p, 0x40000000);
}

static u8 *handler(u8 *p, const char *type, const char *sub, const char *name, u32 n)
{
    u8 *a = p;
    p = tag(tag(w32(begin(p, "hdlr"), 0), type), sub);
    p = w8(zero(p, 12), n);
    p = copy(p, (const u8 *)name, n);
    end(a, p);
    return p;
}

u32 live_close(live_mov *m, u32 ticks, s32 cover, const char *id)
{
    u8 *p = m->p, *moov, *trak, *mdia, *minf, *stbl, *a, *b, *c;
    u32 dur = ticks * (u32)m->n, still, i, n;
    u32 when = ticks * (u32)cover;
    static const char key[] = "com.apple.quicktime.content.identifier";

    if (!m->n || m->end - p < 2048)
        return 0;
    still = (u32)(p - m->buf);                           /* one metadata item: size 9, key 1, value -1 */
    p = w8(w32(w32(p, 9), 1), 0xFF);
    end(m->buf + 28, p);

    moov = p;
    p = begin(p, "moov");
    a = p;
    p = zero(begin(p, "mvhd"), 12);
    p = w32(w32(w32(p, 600), dur), 0x10000);
    p = zero(w16(p, 0x100), 10);
    p = zero(matrix(p), 24);
    p = w32(p, 3);
    end(a, p);

    trak = p;
    p = begin(p, "trak");
    a = p;
    p = zero(w32(begin(p, "tkhd"), 0xF), 8);
    p = w32(zero(w32(p, 1), 4), dur);
    p = matrix(zero(p, 16));
    p = w32(w32(p, (u32)m->w << 16), (u32)m->h << 16);
    end(a, p);
    mdia = p;
    p = begin(p, "mdia");
    a = p;
    p = zero(begin(p, "mdhd"), 12);
    p = w32(w32(w32(p, 600), dur), 0x55C40000);
    end(a, p);
    p = handler(p, "mhlr", "vide", "Core Media Video", 16);
    minf = p;
    p = begin(p, "minf");
    p = zero(w32(tag(w32(p, 20), "vmhd"), 1), 8);
    p = handler(p, "dhlr", "alis", "Core Media Data Handler", 23);
    a = p;
    p = begin(p, "dinf");
    b = p;
    p = w32(w32(begin(p, "dref"), 0), 1);
    p = w32(tag(w32(p, 12), "alis"), 1);
    end(b, p);
    end(a, p);
    stbl = p;
    p = begin(p, "stbl");
    a = p;
    p = w32(w32(begin(p, "stsd"), 0), 1);
    b = p;
    p = w16(zero(begin(p, "avc1"), 6), 1);
    p = zero(p, 16);
    p = w16(w16(p, (u32)m->w), (u32)m->h);
    p = w32(w32(p, 0x480000), 0x480000);
    p = w16(zero(p, 4), 1);
    p = w16(w16(zero(p, 32), 24), 0xFFFF);
    c = p;                                               /* avcC */
    p = begin(p, "avcC") + 8;
    n = h264_sps(p, m->w, m->h);
    c[8] = 1; c[9] = p[1]; c[10] = p[2]; c[11] = p[3]; c[12] = 0xFF; c[13] = 0xE1;
    w16(c + 14, n);
    p += n;
    p = w8(p, 1);
    n = h264_pps(p + 2, m->qp);
    p = w16(p, n) + n;
    end(c, p);
    p = tag(tag(w32(p, 18), "colr"), "nclc");
    p = w16(w16(w16(p, 1), 1), 6);
    end(b, p);
    end(a, p);
    p = w32(w32(w32(w32(tag(w32(p, 24), "stts"), 0), 1), (u32)m->n), ticks);
    p = w32(w32(tag(w32(p, 28), "stsc"), 0), 1);
    p = w32(w32(w32(p, 1), (u32)m->n), 1);               /* all pictures in one chunk */
    p = w32(w32(w32(tag(w32(p, 20 + 4 * (u32)m->n), "stsz"), 0), 0), (u32)m->n);
    for (i = 0; i < (u32)m->n; i++)
        p = w32(p, m->size[i]);
    p = w32(w32(w32(tag(w32(p, 20), "stco"), 0), 1), 36);
    end(stbl, p);
    end(minf, p);
    end(mdia, p);
    end(trak, p);

    trak = p;                                            /* still-image-time */
    p = copy(p, still_trak, 572);
    w32(trak + 28, 2);
    if (when) {                                          /* first an empty edit of that length */
        w32(trak + 36, when + 1);
        p = trak + 100;
        p = tag(w32(p, 48), "edts");
        p = w32(w32(tag(w32(p, 40), "elst"), 0), 2);
        p = w32(w32(w32(p, when), 0xFFFFFFFF), 0x10000);
        p = w32(w32(w32(p, 1), 0), 0x10000);
        p = copy(p, still_trak + 136, 572 - 136);
        end(trak, p);
    }
    w32(p - 4, still);

    a = p;                                               /* content identifier */
    p = begin(p, "meta");
    b = p;
    p = zero(tag(zero(begin(p, "hdlr"), 8), "mdta"), 14);
    end(b, p);
    b = p;
    p = w32(w32(begin(p, "keys"), 0), 1);
    p = tag(w32(p, 8 + 38), "mdta");
    p = copy(p, (const u8 *)key, 38);
    end(b, p);
    b = p;
    p = begin(p, "ilst");
    c = p;
    p = w32(w32(p, 0), 1);
    p = w32(w32(tag(w32(p, 16 + 36), "data"), 1), 0);
    p = copy(p, (const u8 *)id, 36);
    end(c, p);
    end(b, p);
    end(a, p);
    end(moov, p);
    m->p = p;
    return (u32)(p - m->buf);
}

void live_note(u8 *p, const char *id)
{
    static const u8 head[32] = "Apple iOS\0\0\1MM\0\1\0\x11\0\2\0\0\0\x25\0\0\0\x20\0\0\0";
    copy(copy(p, head, 32), (const u8 *)id, 36);
    p[68] = 0;
}

static u32 le16(const u8 *p) { return p[0] | (u32)p[1] << 8; }
static u32 le32(const u8 *p) { return le16(p) | le16(p + 2) << 16; }

/* entry of a tag in a little endian directory; offsets count from the TIFF header at t */
static const u8 *entry(const u8 *t, u32 room, u32 at, u32 want)
{
    u32 n, i;
    if (at > room || room - at < 2)
        return 0;
    n = le16(t + at);
    if (n > 200 || room - at < 2 + 12 * n)
        return 0;
    for (i = 0; i < n; i++)
        if (le16(t + at + 2 + 12 * i) == want)
            return t + at + 2 + 12 * i;
    return 0;
}

u32 live_note_at(const u8 *j, u32 have)
{
    const u8 *t = j + 12, *e;
    u32 seg, room, off, n;
    if (have < 64 || j[0] != 0xFF || j[1] != 0xD8 || j[2] != 0xFF || j[3] != 0xE1)
        return 0;
    if (j[6] != 'E' || j[7] != 'x' || j[8] != 'i' || j[9] != 'f' || t[0] != 'I' || t[1] != 'I')
        return 0;
    seg = ((u32)j[4] << 8 | j[5]) + 4;                   /* end of the segment in the file */
    room = (have < seg ? have : seg) - 12;
    e = entry(t, room, le32(t + 4), 0x8769);
    if (!e)
        return 0;
    e = entry(t, room, le32(e + 8), 0x927C);
    if (!e || le16(e + 2) != 7)
        return 0;
    n = le32(e + 4);
    off = le32(e + 8);
    if (n < LIVE_NOTE || off > seg - 12 || seg - 12 - off < LIVE_NOTE)
        return 0;
    return 12 + off;
}

static u8 hex(u32 v) { v &= 15; return (u8)(v < 10 ? '0' + v : 'A' + v - 10); }

void live_id(char *id, u32 a, u32 b, u32 c, u32 d)
{
    u32 v[4], i, k = 0;
    /* mix the four numbers so that similar pictures get different texts */
    v[0] = a; v[1] = b; v[2] = c; v[3] = d;
    for (i = 0; i < 16; i++) {
        u32 x = v[i & 3] ^ v[(i + 1) & 3] << 7 ^ v[(i + 3) & 3] >> 9;
        v[i & 3] = (x ^ x >> 15) * 0x9E3779B1u + 0x6D2B79F5u;
    }
    v[1] = (v[1] & 0xFFFF0FFF) | 0x4000;                 /* version 4, variant 1 */
    v[2] = (v[2] & 0x3FFFFFFF) | 0x80000000;
    for (i = 0; i < 32; i++) {
        if (i == 8 || i == 12 || i == 16 || i == 20)
            id[k++] = '-';
        id[k++] = (char)hex(v[i >> 3] >> (28 - 4 * (i & 7)));
    }
}
