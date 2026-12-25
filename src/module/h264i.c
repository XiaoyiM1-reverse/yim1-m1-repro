/* Small H.264 encoder for the YI M1: intra pictures only, constrained baseline, CAVLC.
 *
 * Every macroblock is Intra 16x16.  Each row of macroblocks is a slice of its own, so only the left neighbour matters:
 * the prediction is "horizontal" or "mean of the left edge", and only the right edge of a macroblock has to be
 * reconstructed.  No library calls, no writable static data, no division, no 64 bit arithmetic. */
#include "h264i.h"

/* ------------------------------------------------------------------ tables of the standard (CAVLC, index 4 * total + ones) */
static const u8 ct_len[3][68] = {
    {1,0,0,0, 6,2,0,0, 8,6,3,0, 9,8,7,5, 10,9,8,6, 11,10,9,7, 13,11,10,8, 13,13,11,9, 13,13,13,10,
     14,14,13,11, 14,14,14,13, 15,15,14,14, 15,15,15,14, 16,15,15,15, 16,16,16,15, 16,16,16,16, 16,16,16,16},
    {2,0,0,0, 6,2,0,0, 6,5,3,0, 7,6,6,4, 8,6,6,4, 8,7,7,5, 9,8,8,6, 11,9,9,6, 11,11,11,7,
     12,11,11,9, 12,12,12,11, 12,12,12,11, 13,13,13,12, 13,13,13,13, 13,14,13,13, 14,14,14,13, 14,14,14,14},
    {4,0,0,0, 6,4,0,0, 6,5,4,0, 6,5,5,4, 7,5,5,4, 7,5,5,4, 7,6,6,4, 7,6,6,4, 8,7,7,5,
     8,8,7,6, 9,8,8,7, 9,9,8,8, 9,9,9,8, 10,9,9,9, 10,10,10,10, 10,10,10,10, 10,10,10,10}};
static const u8 ct_bits[3][68] = {
    {1,0,0,0, 5,1,0,0, 7,4,1,0, 7,6,5,3, 7,6,5,3, 7,6,5,4, 15,6,5,4, 11,14,5,4, 8,10,13,4,
     15,14,9,4, 11,10,13,12, 15,14,9,12, 11,10,13,8, 15,1,9,12, 11,14,13,8, 7,10,9,12, 4,6,5,8},
    {3,0,0,0, 11,2,0,0, 7,7,3,0, 7,10,9,5, 7,6,5,4, 4,6,5,6, 7,6,5,8, 15,6,5,4, 11,14,13,4,
     15,10,9,4, 11,14,13,12, 8,10,9,8, 15,14,13,12, 11,10,9,12, 7,11,6,8, 9,8,10,1, 7,6,5,4},
    {15,0,0,0, 15,14,0,0, 11,15,13,0, 8,12,14,12, 15,10,11,11, 11,8,9,10, 9,14,13,9, 8,10,9,8, 15,14,13,13,
     11,14,10,12, 15,10,13,12, 11,14,9,12, 8,10,13,8, 13,7,9,12, 9,12,11,10, 5,8,7,6, 1,4,3,2}};
static const u8 cdc_len[20] = {2,0,0,0, 6,1,0,0, 6,6,3,0, 6,7,7,6, 6,8,8,7};
static const u8 cdc_bits[20] = {1,0,0,0, 7,1,0,0, 4,6,1,0, 3,3,2,5, 2,3,2,0};
static const u8 tz_len[15][16] = {
    {1,3,3,4,4,5,5,6,6,7,7,8,8,9,9,9}, {3,3,3,3,3,4,4,4,4,5,5,6,6,6,6,0}, {4,3,3,3,4,4,3,3,4,5,5,6,5,6,0,0},
    {5,3,4,4,3,3,3,4,3,4,5,5,5,0,0,0}, {4,4,4,3,3,3,3,3,4,5,4,5,0,0,0,0}, {6,5,3,3,3,3,3,3,4,3,6,0,0,0,0,0},
    {6,5,3,3,3,2,3,4,3,6,0,0,0,0,0,0}, {6,4,5,3,2,2,3,3,6,0,0,0,0,0,0,0}, {6,6,4,2,2,3,2,5,0,0,0,0,0,0,0,0},
    {5,5,3,2,2,2,4,0,0,0,0,0,0,0,0,0}, {4,4,3,3,1,3,0,0,0,0,0,0,0,0,0,0}, {4,4,2,1,3,0,0,0,0,0,0,0,0,0,0,0},
    {3,3,1,2,0,0,0,0,0,0,0,0,0,0,0,0}, {2,2,1,0,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,0,0,0,0,0,0,0,0,0,0,0,0,0,0}};
static const u8 tz_bits[15][16] = {
    {1,3,2,3,2,3,2,3,2,3,2,3,2,3,2,1}, {7,6,5,4,3,5,4,3,2,3,2,3,2,1,0,0}, {5,7,6,5,4,3,4,3,2,3,2,1,1,0,0,0},
    {3,7,5,4,6,5,4,3,3,2,2,1,0,0,0,0}, {5,4,3,7,6,5,4,3,2,1,1,0,0,0,0,0}, {1,1,7,6,5,4,3,2,1,1,0,0,0,0,0,0},
    {1,1,5,4,3,3,2,1,1,0,0,0,0,0,0,0}, {1,1,1,3,3,2,2,1,0,0,0,0,0,0,0,0}, {1,0,1,3,2,1,1,1,0,0,0,0,0,0,0,0},
    {1,0,1,3,2,1,1,0,0,0,0,0,0,0,0,0}, {0,1,1,2,1,3,0,0,0,0,0,0,0,0,0,0}, {0,1,1,1,1,0,0,0,0,0,0,0,0,0,0,0},
    {0,1,1,1,0,0,0,0,0,0,0,0,0,0,0,0}, {0,1,1,0,0,0,0,0,0,0,0,0,0,0,0,0}, {0,1,0,0,0,0,0,0,0,0,0,0,0,0,0,0}};
static const u8 ctz_len[3][4] = {{1,2,3,3}, {1,2,2,0}, {1,1,0,0}};
static const u8 ctz_bits[3][4] = {{1,1,1,0}, {1,1,0,0}, {1,0,0,0}};
static const u8 run_len[7][15] = {
    {1,1}, {1,2,2}, {2,2,2,2}, {2,2,2,3,3}, {2,2,3,3,3,3}, {2,3,3,3,3,3,3}, {3,3,3,3,3,3,3,4,5,6,7,8,9,10,11}};
static const u8 run_bits[7][15] = {
    {1,0}, {1,1,0}, {3,2,1,0}, {3,2,1,1,0}, {3,2,3,2,1,0}, {3,0,1,3,2,5,4}, {7,6,5,4,3,2,1,1,1,1,1,1,1,1,1}};

static const u8 zigzag[16] = {0, 1, 4, 8, 5, 2, 3, 6, 9, 12, 13, 10, 7, 11, 14, 15};
/* order of the 4x4 blocks in the stream: position as 4 * row + column */
static const u8 order[16] = {0, 1, 4, 5, 2, 3, 6, 7, 8, 9, 12, 13, 10, 11, 14, 15};
static const u16 mf[6][3] = {{13107,5243,8066}, {11916,4660,7490}, {10082,4194,6554}, {9362,3647,5825}, {8192,3355,5243}, {7282,2893,4559}};
static const u8 dq[6][3] = {{10,16,13}, {11,18,14}, {13,20,16}, {14,23,18}, {16,25,20}, {18,29,23}};
static const u8 qp_chroma[22] = {29,30,31,32,32,33,34,34,35,35,36,36,37,37,37,38,38,38,39,39,39,39};
static const u8 kind[16] = {0, 2, 0, 2, 2, 1, 2, 1, 0, 2, 0, 2, 2, 1, 2, 1};

/* ------------------------------------------------------------------ bits */
static void byte_out(h264_enc *e, u32 b)
{
    if (e->zeros >= 2 && b <= 3) {
        if (e->p < e->end)
            *e->p = 3;
        e->p++;
        e->zeros = 0;
    }
    if (e->p < e->end)
        *e->p = (u8)b;
    e->p++;
    e->zeros = b ? 0 : e->zeros + 1;
}

static void put(h264_enc *e, u32 v, s32 n)              /* n = 1..24, v < 2^n */
{
    e->free -= n;
    e->acc |= v << e->free;
    while (e->free <= 24) {
        byte_out(e, e->acc >> 24);
        e->acc <<= 8;
        e->free += 8;
    }
}

static void put_ue(h264_enc *e, u32 v)
{
    s32 n = 0;
    v++;
    while (v >> (n + 1))
        n++;
    if (n)
        put(e, 0, n);
    put(e, v, n + 1);
}

static void put_se(h264_enc *e, s32 v)
{
    put_ue(e, v > 0 ? (u32)(2 * v - 1) : (u32)(-2 * v));
}

static void finish(h264_enc *e)                          /* stop bit and alignment */
{
    put(e, 1, 1);
    if (e->free & 7)
        put(e, 0, e->free & 7);
}

/* ------------------------------------------------------------------ one block of coefficients; returns the number of them */
static s32 block(h264_enc *e, const s16 *c, s32 first, s32 n, s32 nc)
{
    s16 lev[16];
    u8 run[16];
    s32 total = 0, ones = 0, zeros = 0, i, k, r = 0, sl, open;

    for (i = first; i < 16 && i < first + n; i++) {      /* from low to high frequency */
        s32 v = c[nc < 0 ? i : zigzag[i]];
        if (v) {
            lev[total] = (s16)v;
            run[total++] = (u8)r;
            zeros += r;
            r = 0;
        } else
            r++;
    }
    for (k = total - 1; k >= 0 && ones < 3 && (lev[k] == 1 || lev[k] == -1); k--)
        ones++;
    i = 4 * total + ones;
    if (nc < 0)
        put(e, cdc_bits[i], cdc_len[i]);
    else if (nc >= 8)
        put(e, total ? (u32)(4 * (total - 1) + ones) : 3, 6);
    else {
        s32 t = nc < 2 ? 0 : nc < 4 ? 1 : 2;
        put(e, ct_bits[t][i], ct_len[t][i]);
    }
    if (!total)
        return 0;
    for (k = total - 1; k >= total - ones; k--)
        put(e, lev[k] < 0, 1);
    sl = total > 10 && ones < 3;
    open = ones < 3;
    for (; k >= 0; k--) {
        s32 v = lev[k], a = v < 0 ? -v : v, code = v < 0 ? 2 * a - 1 : 2 * a - 2;
        if (open)
            code -= 2;
        open = 0;
        if (!sl) {
            if (code < 14)
                put(e, 1, code + 1);
            else if (code < 30) {
                put(e, 1, 15);
                put(e, (u32)(code - 14), 4);
            } else {
                put(e, 1, 16);
                put(e, (u32)(code - 30), 12);
            }
            sl = 1;
        } else if (code < 15 << sl) {
            put(e, 1, (code >> sl) + 1);
            put(e, (u32)code & ((1u << sl) - 1), sl);
        } else {
            put(e, 1, 16);
            put(e, (u32)(code - (15 << sl)), 12);
        }
        if (a > 3 << (sl - 1) && sl < 6)
            sl++;
    }
    if (total < n) {
        if (nc < 0)
            put(e, ctz_bits[total - 1][zeros], ctz_len[total - 1][zeros]);
        else
            put(e, tz_bits[total - 1][zeros], tz_len[total - 1][zeros]);
    }
    for (k = total - 1; k > 0 && zeros > 0; k--) {
        s32 t = zeros > 6 ? 6 : zeros - 1;
        put(e, run_bits[t][run[k]], run_len[t][run[k]]);
        zeros -= run[k];
    }
    return total;
}

/* ------------------------------------------------------------------ transforms */
static void forward(const u8 *s, s32 stride, const s32 *pred, s32 pstep, s16 *o)
{
    s32 t[16], i;
    for (i = 0; i < 4; i++, s += stride) {
        s32 q = pred[i * pstep], a, b, c, d;
        s32 x0 = s[0] - q, x1 = s[1] - q, x2 = s[2] - q, x3 = s[3] - q;
        a = x0 + x3; b = x1 + x2; c = x1 - x2; d = x0 - x3;
        t[4 * i] = a + b; t[4 * i + 1] = 2 * d + c; t[4 * i + 2] = a - b; t[4 * i + 3] = d - 2 * c;
    }
    for (i = 0; i < 4; i++) {
        s32 a = t[i] + t[12 + i], b = t[4 + i] + t[8 + i], c = t[4 + i] - t[8 + i], d = t[i] - t[12 + i];
        o[i] = (s16)(a + b); o[4 + i] = (s16)(2 * d + c); o[8 + i] = (s16)(a - b); o[12 + i] = (s16)(d - 2 * c);
    }
}

/* quantise the 15 AC coefficients in place; returns "any left" */
static s32 quant_ac(s16 *c, const u16 *m, s32 f, s32 bits)
{
    s32 i, any = 0;
    for (i = 1; i < 16; i++) {
        s32 v = c[i], a = v < 0 ? -v : v;
        a = (a * m[kind[i]] + f) >> bits;
        any |= a;
        c[i] = (s16)(v < 0 ? -a : a);
    }
    return any;
}

/* right column of a reconstructed block; dc is already scaled, c holds the levels */
static void edge(const s16 *c, s32 dc, const u8 *v, s32 sh, const s32 *pred, s32 pstep, u8 *out, s32 ac)
{
    s32 t[4], i;
    if (!ac) {
        dc = (dc + 32) >> 6;
        for (i = 0; i < 4; i++) {
            s32 x = pred[i * pstep] + dc;
            out[i] = (u8)(x < 0 ? 0 : x > 255 ? 255 : x);
        }
        return;
    }
    for (i = 0; i < 4; i++) {                            /* rows: only the value for column 3 is needed */
        const s16 *r = c + 4 * i;
        s32 a = i ? (r[0] * v[kind[4 * i]]) << sh : dc;
        s32 b = (r[1] * v[kind[4 * i + 1]]) << sh, d = (r[2] * v[kind[4 * i + 2]]) << sh, f = (r[3] * v[kind[4 * i + 3]]) << sh;
        t[i] = a + d - (b + (f >> 1));                   /* e0 - e3 with e0 = a + d, e3 = b + f / 2 */
    }
    {
        s32 e0 = t[0] + t[2], e1 = t[0] - t[2], e2 = (t[1] >> 1) - t[3], e3 = t[1] + (t[3] >> 1), x[4];
        x[0] = e0 + e3; x[1] = e1 + e2; x[2] = e1 - e2; x[3] = e0 - e3;
        for (i = 0; i < 4; i++) {
            s32 y = pred[i * pstep] + ((x[i] + 32) >> 6);
            out[i] = (u8)(y < 0 ? 0 : y > 255 ? 255 : y);
        }
    }
}

/* ------------------------------------------------------------------ one macroblock */
static void load(h264_enc *e, const h264_pic *p, s32 mx, s32 my)
{
    const u8 *y = p->y + 16 * (my * p->ystride + mx * p->ystep), *c = p->c + 8 * ((my * p->cstride << p->c422) + mx * p->cstep);
    const u8 *yl = e->ylut, *cl = e->clut;
    u8 *o = e->mb;
    s32 i, k, st = p->ystep, cs = p->cstep, n = p->cr;
    for (i = 0; i < 16; i++, y += p->ystride)
        for (k = 0; k < 16; k++)
            *o++ = yl ? yl[y[k * st]] : y[k * st];
    for (i = 0; i < 8; i++, c += p->cstride << p->c422, o += 8)
        for (k = 0; k < 8; k++) {
            const u8 *q = c + k * cs;
            s32 b = q[0], r = q[n];
            if (p->c422) {
                b = (b + q[p->cstride] + 1) >> 1;
                r = (r + q[p->cstride + n] + 1) >> 1;
            }
            o[k] = (u8)(cl ? cl[b] : b);
            o[k + 64] = (u8)(cl ? cl[r] : r);
        }
}

static s32 differ(const u8 *s, const u8 *left, s32 mean)  /* > 0: the mean predicts better than the left edge */
{
    s32 i, k, d = 0;
    for (i = 1; i < 16; i += 4, s += 64)
        for (k = 1; k < 16; k += 2) {
            s32 a = s[16 + k] - left[i], b = s[16 + k] - mean;
            d += (a < 0 ? -a : a) - (b < 0 ? -b : b);
        }
    return d;
}

static void macroblock(h264_enc *e, s32 left)
{
    static const s32 grey = 128;
    s32 pl[16], pc[2][8], i, j, k, mode, cmode, any = 0, cac = 0, cdc = 0, qp = e->qp, q6 = 0, qr = qp, c6 = 0, cr = e->qpc;
    s32 bits, f, dc[16], cd[2][4], rdc[16], nz[16], step;
    const s32 *yp;
    s16 *co = e->co;

    while (qr >= 6) { qr -= 6; q6++; }
    while (cr >= 6) { cr -= 6; c6++; }
    /* prediction */
    if (left) {
        s32 m = 8;
        for (i = 0; i < 16; i++)
            m += e->right[i];
        m >>= 4;
        mode = differ(e->mb, e->right, m) > 0 ? 2 : 1;
        for (i = 0; i < 16; i++)
            pl[i] = mode == 2 ? m : e->right[i];
        yp = pl;
        step = 1;
        cmode = 1;                                       /* chroma: horizontal */
        for (j = 0; j < 2; j++)
            for (i = 0; i < 8; i++)
                pc[j][i] = e->right[16 + 8 * j + i];
    } else {
        mode = 2;
        cmode = 0;
        yp = &grey;
        step = 0;
        for (j = 0; j < 2; j++)
            for (i = 0; i < 8; i++)
                pc[j][i] = 128;
    }
    /* luma: transform, AC */
    bits = 15 + q6;
    f = (1 << bits) / 3;
    for (i = 0; i < 16; i++) {
        s16 *b = co + 16 * i;
        s32 r = i >> 2, c = i & 3;
        forward(e->mb + 64 * r + 4 * c, 16, yp + 4 * r * step, step, b);
        dc[i] = b[0];
        b[0] = 0;
        any |= nz[i] = quant_ac(b, mf[qr], f, bits);
    }
    /* luma DC */
    for (k = 0; k < 2; k++)
        for (i = 0; i < 4; i++) {
            s32 *d = k ? dc + i : dc + 4 * i, s = k ? 4 : 1;
            s32 a = d[0] + d[3 * s], b = d[s] + d[2 * s], c = d[s] - d[2 * s], g = d[0] - d[3 * s];
            d[0] = a + b; d[s] = g + c; d[2 * s] = a - b; d[3 * s] = g - c;
        }
    {
        s16 lv[16];
        s32 g[16];
        for (i = 0; i < 16; i++) {
            s32 v = dc[i], a = ((v < 0 ? -v : v) + 1) >> 1;
            a = (a * mf[qr][0] + 2 * f) >> (bits + 1);
            lv[i] = (s16)(v < 0 ? -a : a);
            g[i] = lv[i];
        }
        for (k = 0; k < 2; k++)
            for (i = 0; i < 4; i++) {
                s32 *d = k ? g + i : g + 4 * i, s = k ? 4 : 1;
                s32 a = d[0] + d[3 * s], b = d[s] + d[2 * s], c = d[s] - d[2 * s], h = d[0] - d[3 * s];
                d[0] = a + b; d[s] = h + c; d[2 * s] = a - b; d[3 * s] = h - c;
            }
        for (i = 0; i < 16; i++) {
            s32 v = g[i] * dq[qr][0];
            rdc[i] = q6 >= 2 ? v << (q6 - 2) : (v + (1 << (1 - q6))) >> (2 - q6);
        }
        /* chroma */
        for (j = 0; j < 2; j++) {
            s32 t[4], cb = 15 + c6, cf = (1 << cb) / 3;
            for (i = 0; i < 4; i++) {
                s16 *b = co + 256 + 64 * j + 16 * i;
                forward(e->mb + 256 + 64 * j + 32 * (i >> 1) + 4 * (i & 1), 8, pc[j] + 4 * (i >> 1), 1, b);
                t[i] = b[0];
                b[0] = 0;
                cac |= quant_ac(b, mf[cr], cf, cb);
            }
            {
                s32 a = t[0] + t[1], b = t[0] - t[1], c = t[2] + t[3], d = t[2] - t[3], o[4];
                o[0] = a + c; o[1] = b + d; o[2] = a - c; o[3] = b - d;
                for (i = 0; i < 4; i++) {
                    s32 v = o[i], z = ((v < 0 ? -v : v) * mf[cr][0] + 2 * cf) >> (cb + 1);
                    cd[j][i] = v < 0 ? -z : z;
                    cdc |= z;
                }
            }
        }
        /* syntax */
        i = cac ? 2 : cdc ? 1 : 0;
        put_ue(e, (u32)(1 + mode + 4 * i + (any ? 12 : 0)));
        put_ue(e, (u32)cmode);
        put(e, 1, 1);                                    /* no change of the quantiser */
        block(e, lv, 0, 16, left ? e->nleft[0] : 0);
        k = i;
    }
    if (any) {
        u8 n[16];
        for (i = 0; i < 16; i++) {
            s32 b = order[i], a = -1, t = -1, nc;
            if (b & 3)
                a = n[b - 1];
            else if (left)
                a = e->nleft[b >> 2];
            if (b > 3)
                t = n[b - 4];
            nc = a >= 0 && t >= 0 ? (a + t + 1) >> 1 : a >= 0 ? a : t >= 0 ? t : 0;
            n[b] = (u8)block(e, co + 16 * b, 1, 15, nc);
        }
        for (i = 0; i < 4; i++)
            e->nleft[i] = n[4 * i + 3];
    } else
        for (i = 0; i < 4; i++)
            e->nleft[i] = 0;
    if (k)
        for (j = 0; j < 2; j++) {
            s16 t[4];
            for (i = 0; i < 4; i++)
                t[i] = (s16)cd[j][i];
            block(e, t, 0, 4, -1);
        }
    for (j = 0; j < 2; j++) {
        u8 n[4] = {0, 0, 0, 0};
        if (k == 2)
            for (i = 0; i < 4; i++) {
                s32 a = i & 1 ? n[i - 1] : left ? e->nleft[4 + 2 * j + (i >> 1)] : -1, t = i > 1 ? n[i - 2] : -1;
                n[i] = (u8)block(e, co + 256 + 64 * j + 16 * i, 1, 15, a >= 0 && t >= 0 ? (a + t + 1) >> 1 : a >= 0 ? a : t >= 0 ? t : 0);
            }
        e->nleft[4 + 2 * j] = n[1];
        e->nleft[5 + 2 * j] = n[3];
    }
    /* right edge for the next macroblock */
    for (i = 0; i < 4; i++)
        edge(co + 16 * (4 * i + 3), rdc[4 * i + 3], dq[qr], q6, yp + 4 * i * step, step, e->right + 4 * i, nz[4 * i + 3]);
    for (j = 0; j < 2; j++) {
        s32 *c = cd[j], b1 = c[0] - c[1] + c[2] - c[3], b3 = c[0] - c[1] - c[2] + c[3];
        edge(co + 256 + 64 * j + 16, ((b1 * dq[cr][0]) << c6) >> 1, dq[cr], c6, pc[j], 1, e->right + 16 + 8 * j, cac);
        edge(co + 256 + 64 * j + 48, ((b3 * dq[cr][0]) << c6) >> 1, dq[cr], c6, pc[j] + 4, 1, e->right + 20 + 8 * j, cac);
    }
}

/* ------------------------------------------------------------------ units */
static void begin(h264_enc *e, u8 *out, u8 *end)
{
    e->p = out;
    e->end = end;
    e->acc = 0;
    e->free = 32;
    e->zeros = 0;
}

u32 h264_sps(u8 *out, s32 w, s32 h)
{
    h264_enc e;
    begin(&e, out, out + 64);
    put(&e, 0x67, 8);
    put(&e, 66, 8);                                      /* baseline */
    put(&e, 0xC0, 8);
    put(&e, 40, 8);                                      /* level 4.0 */
    put_ue(&e, 0);
    put_ue(&e, 0);                                       /* frame_num: 4 bits */
    put_ue(&e, 2);                                       /* output order = decoding order */
    put_ue(&e, 1);
    put(&e, 0, 1);
    put_ue(&e, (u32)((w + 15) >> 4) - 1);
    put_ue(&e, (u32)((h + 15) >> 4) - 1);
    put(&e, 3, 2);                                       /* frames only, direct 8x8 */
    if ((w | h) & 15) {
        put(&e, 1, 1);
        put_ue(&e, 0);
        put_ue(&e, (u32)(-w & 15) >> 1);
        put_ue(&e, 0);
        put_ue(&e, (u32)(-h & 15) >> 1);
    } else
        put(&e, 0, 1);
    put(&e, 1, 1);                                       /* VUI: BT.601 matrix, video range */
    put(&e, 0, 2);
    put(&e, 1, 1);
    put(&e, 5, 3);
    put(&e, 0, 1);
    put(&e, 1, 1);
    put(&e, 1, 8);                                       /* primaries BT.709, transfer BT.709, matrix SMPTE 170M */
    put(&e, 1, 8);
    put(&e, 6, 8);
    put(&e, 0, 1);
    put(&e, 0, 4);                                       /* timing, nal hrd, vcl hrd, pic_struct */
    put(&e, 0, 1);                                       /* bitstream restriction */
    finish(&e);
    return (u32)(e.p - out);
}

u32 h264_pps(u8 *out, s32 qp)
{
    h264_enc e;
    begin(&e, out, out + 64);
    put(&e, 0x68, 8);
    put(&e, 3, 2);                                       /* ids 0, 0 */
    put(&e, 0, 2);                                       /* CAVLC */
    put(&e, 7, 3);                                       /* one slice group, no references */
    put(&e, 0, 3);
    put_se(&e, qp - 26);
    put_se(&e, 0);
    put_se(&e, 0);
    put(&e, 0, 3);
    finish(&e);
    return (u32)(e.p - out);
}

u8 *h264_frame(h264_enc *e, const h264_pic *pic, u8 *out, u8 *end, s32 w, s32 h, s32 qp, u32 number)
{
    s32 x, y;
    e->w = (w + 15) >> 4;
    e->h = (h + 15) >> 4;
    e->qp = qp;
    e->qpc = qp < 30 ? qp : qp_chroma[qp - 30];
    for (y = 0; y < e->h; y++) {
        u8 *at = out;
        u32 n;
        if (end - out < 64)
            return 0;
        begin(e, out + 4, end);
        put(e, 0x65, 8);
        put_ue(e, (u32)(y * e->w));
        put_ue(e, 7);
        put_ue(e, 0);
        put(e, 0, 4);
        put_ue(e, number & 1);
        put(e, 0, 2);
        put_se(e, 0);
        for (x = 0; x < e->w; x++) {
            load(e, pic, x, y);
            macroblock(e, x);
        }
        finish(e);
        if (e->p > end)
            return 0;
        n = (u32)(e->p - at) - 4;
        at[0] = (u8)(n >> 24); at[1] = (u8)(n >> 16); at[2] = (u8)(n >> 8); at[3] = (u8)n;
        out = e->p;
    }
    return out;
}
