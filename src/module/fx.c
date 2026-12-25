/* fx.c - film effects in a finished 4:2:2 picture: grain, light leak, halation, expired film, dark corners, soft glow.  filter.c includes it; for pictures
   on the PC the same source is compiled with PC_TEST (sim/fxpic.py).
   One word = two pixels: Cb<<24 | Yleft<<16 | Cr<<8 | Yright, full range.
   Everything goes through a small buffer in the cache: 8 words in, kernels, 8 words out; the picture itself is touched once.
   light() : local light = affine map per cell (16x16 pixels), linear in between: leak, halation, soft glow, vignette
   grain() : table [noise][brightness]: grain, tone curve, fog; optional chroma gain and colour cast by brightness */
typedef unsigned int u32; typedef int s32; typedef unsigned char u8; typedef unsigned short u16; typedef short s16;
#define M 0x00FF00FFu
#define NC 516                                           /* corners per row: 8160 / 16 + 1, rounded up */
#define PIECE 128                                        /* words per piece: 256 pixels */
#define GW 482
#define GH 272
#define RW 256                                           /* small tile of noise: units (two pixels each) x lines */
#define RH 256
#define NW 512                                           /* large one: 1024 pixels x 512 lines */
#define NH 512

struct set { u32 grain, size, leak, hal, vig, glow, old, seed, top; };   /* 0 = off, 1 weak, 2 strong; size 0 small 1 large; top: the leak comes from the upper edge */
struct pic { u32 *at; s32 w, h, line; };                 /* pixels; line = words from line to line */
struct corner { u32 gain, y, c; };                       /* gain of Y << 23 | gain of C << 7 ; add Y pair ; add C pair */
struct work {
    u8 tone[16 * 256];                                   /* [noise << 8 | y] */
    u32 cast[32]; u32 cgain;
    u8 noise[NH * (NW + PIECE)];                         /* the first PIECE units of a line again at its end */
    s16 raw[RW * RH], line[2][NW];
    u32 from[NH / 64][NW / 128];                         /* place in the small tile, line << 16 | unit */
    struct corner cur[NC], step[NC], nxt[NC], loc[36];
    u32 buf[PIECE];
    u8 hal[GW * GH], glow[(GW / 4 + 2) * (GH / 4 + 2)]; u8 t1[GW + 16];
    s32 hw, hh, gw, gh, power;                           /* grid sizes; power = 0..256, less when the picture is mostly bright */
    u32 rnd; s32 lk_edge, lk_pos, lk_deep, lk_amp; u8 lk_n[34];
    u8 leakc[65 * 4], excess[256];
};

#ifndef FX_PAUSE
#define FX_PAUSE(k)                                      /* filter.c: let other tasks run now and then */
#endif
static u32 rnd(struct work *k) { return k->rnd = k->rnd * 1664525u + 1013904223u; }
static s32 clip(s32 v) { return v < 0 ? 0 : v > 255 ? 255 : v; }

#ifdef PC_TEST
static void get8(u32 *t, const u32 *f) { for (int i = 0; i < 8; i++) t[i] = f[i]; }
static void put8(u32 *t, const u32 *f) { for (int i = 0; i < 8; i++) t[i] = f[i]; }
static u32 udiv(u32 a, u32 b) { return a / b; }
#else
static inline void get8(u32 *t, const u32 *f)
{ __asm__ volatile("ldmia %1, {r4-r10, r12}\n stmia %0, {r4-r10, r12}" :: "r"(t), "r"(f) : "r4","r5","r6","r7","r8","r9","r10","r12","memory"); }
#define put8 get8
static u32 udiv(u32 a, u32 b) { u32 q = 0; for (s32 i = 31; i >= 0; i--) if (a >> i >= b) { a -= b << i; q |= 1u << i; } return q; }
#endif
static u32 root(u32 v) { u32 r = 0; for (u32 b = 1u << 15; b; b >>= 1) if ((r | b) * (r | b) <= v) r |= b; return r; }

/* ------------------------------------------------------------------ noise: a small tile, closed in both directions, and out of pieces of it a large one
   vp, hp = smoothing steps [1 2 1] down and across; the factor keeps the spread about the same after every step, so nothing overflows and nothing is lost */
static const u8 GAIN[4] = { 104, 76, 70, 68 };           /* / 256, the sum of the weights is 4 */
static const u8 FADE[16] = { 13, 38, 62, 86, 109, 132, 152, 172, 190, 206, 220, 231, 241, 248, 253, 255 };      /* sine: the spread stays the same where two pieces overlap */
static void across(s16 *r, s32 g)
{
    s32 first = r[0], prev = r[RW - 1], now = first, i;
    for (i = 1; i <= RW; i++, r++) { s32 next = i < RW ? r[1] : first; *r = (s16)((prev + 2 * now + next) * g >> 8); prev = now; now = next; }
}
static void downwards(struct work *k, s32 g)
{
    s16 *r = k->raw, *prev = k->line[0], *first = k->line[1]; s32 x, y;
    for (x = 0; x < RW; x++) { first[x] = r[x]; prev[x] = r[(RH - 1) * RW + x]; }
    for (y = 0; y < RH; y++, r += RW) {
        const s16 *next = y < RH - 1 ? r + RW : first;
        for (x = 0; x < RW; x++) { s32 now = r[x]; r[x] = (s16)((prev[x] + 2 * now + next[x]) * g >> 8); prev[x] = (s16)now; }
        FX_PAUSE(k);
    }
}
static void pieces(struct work *k, s32 j, s32 y, s16 *o)                                    /* one line of a row of pieces, each from its own place of the small tile */
{
    for (s32 i = 0; i < NW / 128; i++, o += 128) {
        u32 a = k->from[j][i], b = k->from[j][(i - 1) & (NW / 128 - 1)] + 128;
        const s16 *p = k->raw + ((((a >> 16) + (u32)y) & (RH - 1)) * RW), *q = k->raw + ((((b >> 16) + (u32)y) & (RH - 1)) * RW); s32 x;
        for (x = 0; x < 16; x++) o[x] = (s16)((p[(a + (u32)x) & (RW - 1)] * FADE[x] + q[(b + (u32)x) & (RW - 1)] * FADE[15 - x]) >> 8);
        for (; x < 128; x++) o[x] = p[(a + (u32)x) & (RW - 1)];
    }
}
static void noise_make(struct work *k, s32 vp, s32 hp)
{
    s16 *r = k->raw, *o = k->line[0], *o2 = k->line[1]; s32 x, y, i; u32 sum = 0;
    for (i = 0; i < RW * RH; i++) { u32 a = rnd(k), b = rnd(k); r[i] = (s16)((s32)((a >> 21) + (b >> 21)) - 2047); }
    for (i = 0; i < vp; i++) downwards(k, GAIN[i < 3 ? i : 3]);
    for (i = 0; i < hp; i++) for (y = 0; y < RH; y++) { across(r + y * RW, GAIN[i < 3 ? i : 3]); FX_PAUSE(k); }
    if (vp > 4) for (i = 0; i < RW * RH; i++) r[i] = (s16)(r[i] + ((s32)(rnd(k) >> 21) - 1024) / 2);      /* large grain keeps a little fine grain */
    for (i = 0; i < RW * RH; i += 7) sum += (u32)(r[i] * r[i]) >> 6;
    i = (s32)udiv(3 << 16, root(udiv(sum, RW * RH / 7) << 6) | 1);        /* spread: 3 of the 16 steps */
    for (y = 0; y < NH / 64; y++) for (x = 0; x < NW / 128; x++) k->from[y][x] = rnd(k) >> 8;
    for (y = 0; y < NH; y++) {
        u8 *t = k->noise + y * (NW + PIECE); s32 l = y & 63, j = y >> 6;
        pieces(k, j, l, o);
        if (l < 16) { pieces(k, (j - 1) & (NH / 64 - 1), l + 64, o2); for (x = 0; x < NW; x++) o[x] = (s16)((o[x] * FADE[l] + o2[x] * FADE[15 - l]) >> 8); }
        for (x = 0; x < NW; x++) { s32 v = (o[x] * i + 0x80000) >> 16; t[x] = (u8)(v < 0 ? 0 : v > 15 ? 15 : v); }
        for (x = 0; x < PIECE; x++) t[NW + x] = t[x];
        FX_PAUSE(k);
    }
}

/* grain is strongest in the dark middle tones, weak in white and in black, as on a print */
static const u8 GRAINY[17] = { 60, 118, 158, 186, 206, 220, 228, 230, 226, 216, 202, 184, 162, 136, 106, 72, 40 };
static const u8 OLDY[17]   = { 26, 34, 46, 60, 76, 92, 108, 124, 140, 156, 171, 185, 198, 210, 221, 231, 239 };   /* lifted blacks, soft whites */
static s32 curve(const u8 *t, s32 y) { s32 i = y >> 4; return t[i] + ((t[i + 1] - t[i]) * (y & 15) >> 4); }
static void tone_make(struct work *k, const struct set *s, s32 amp)
{
    for (s32 y = 0; y < 256; y++) {
        s32 b = s->old ? (s->old > 1 ? curve(OLDY, y) : (curve(OLDY, y) + y) >> 1) : y, a = curve(GRAINY, y) * amp;
        for (s32 n = 0; n < 16; n++) k->tone[n << 8 | y] = (u8)clip(b + (((2 * n - 15) * a + 0x4000) >> 15));
    }
    k->cgain = s->old > 1 ? 184 : s->old ? 216 : 256;
    for (s32 i = 0; i < 32; i++) {                       /* old film: shadows a little green-blue, light parts yellow */
        s32 g = 256 - (s32)k->cgain, f = s->old, cb = 128 * g + f * 256 * (3 - i * 9 / 31), cr = 128 * g + f * 256 * (i * 6 / 31 - 3);
        k->cast[i] = (u32)(cb << 16) + (u32)cr;
    }
}

/* ------------------------------------------------------------------ map of bright spots, from the preview */
static void box3(u8 *p, s32 n, s32 st, s32 r, u8 *t, s32 mul)      /* running mean of 2r+1 values in place, borders repeated */
{
    s32 i, sum = 0;
    for (i = 0; i < n; i++) t[i] = p[i * st];
#define T(j) t[(j) < 0 ? 0 : (j) >= n ? n - 1 : (j)]
    for (i = -r; i <= r; i++) sum += T(i);
    for (i = 0; i < n; i++) { p[i * st] = (u8)(sum * mul >> 16); sum += T(i + r + 1) - T(i - r); }
#undef T
}
static void blur(struct work *k, u8 *p, s32 w, s32 h, s32 r, s32 times)
{
    s32 mul = (s32)udiv(65536 + 2 * r, (u32)(2 * r + 1)) , x, y;
    while (times--) { for (y = 0; y < h; y++) { box3(p + y * w, w, 1, r, k->t1, mul); FX_PAUSE(k); } for (x = 0; x < w; x++) { box3(p + x, h, w, r, k->t1, mul); FX_PAUSE(k); } }
}
static void spots(struct work *k, const struct pic *v, const struct set *s)
{
    s32 x, y, i, hw = k->hw = v->w >> 2, hh = k->hh = v->h >> 2, line = v->line; u32 all = 0;
    for (i = 0; i < 256; i++) k->excess[i] = (u8)(i < 214 ? 0 : clip((i - 214) * (i - 214) >> 2));
    for (y = 0; y < hh; y++) {
        const u32 *a = v->at + (4 * y + 1) * line, *b = a + 2 * line; u8 *o = k->hal + y * hw; u32 sum = 0;
        for (x = 0; x < hw; x++, a += 2, b += 2) {
            u32 p = a[0], q = b[1], e = (u32)k->excess[p & 255] + k->excess[p >> 16 & 255] + k->excess[q & 255] + k->excess[q >> 16 & 255];
            e >>= 1; o[x] = (u8)(e > 255 ? 255 : e); sum += o[x];
        }
        all += sum >> 4;
        FX_PAUSE(k);
    }
    all = udiv(all, (u32)(hw * hh) >> 8 | 1) << 4 >> 8;                                   /* mean 0..255 */
    k->power = (s32)udiv(256 * 90, 90 + all);                                              /* mostly white pictures: less */
    k->gw = hw >> 2; k->gh = hh >> 2;
    for (y = 0; y < k->gh; y++) for (x = 0; x < k->gw; x++) {
        const u8 *o = k->hal + y * 4 * hw + x * 4; u32 e = 0;
        for (i = 0; i < 4; i++, o += hw) e += o[0] + o[1] + o[2] + o[3];
        k->glow[y * k->gw + x] = (u8)(e >> 4);
    }
    blur(k, k->glow, k->gw, k->gh, s->glow ? 3 : 2, 3);
    if (s->hal) blur(k, k->hal, hw, hh, 3, 3);
}

/* value at a point of a grid; fx, fy in 1/256 cells */
static s32 at(const u8 *p, s32 w, s32 h, s32 fx, s32 fy)
{
    s32 x, y, a, b; fx -= 128; fy -= 128;
    if (fx < 0) fx = 0; if (fy < 0) fy = 0;
    if (fx > (w - 1) * 256 - 1) fx = (w - 1) * 256 - 1; if (fy > (h - 1) * 256 - 1) fy = (h - 1) * 256 - 1;
    x = fx >> 8; y = fy >> 8; fx &= 255; fy &= 255; p += y * w + x;
    a = p[0] * 256 + (p[1] - p[0]) * fx; b = p[w] * 256 + (p[w + 1] - p[w]) * fx;
    return (a * 256 + (b - a) * fy) >> 16;
}

/* ------------------------------------------------------------------ light leak: light through the door of the camera, from one edge */
/* colour of the light by strength 0..64 in steps of 8: {brightness added, strength of the colour, Cb, Cr} : dark red - orange - warm yellow */
static const u8 LEAKC[9][4] = { {0,0,108,176}, {20,52,104,184}, {46,100,98,190}, {80,136,88,190}, {118,158,76,184}, {154,168,66,174}, {186,168,62,162}, {210,162,68,150}, {226,152,78,143} };
static void leak_make(struct work *k, const struct set *s)
{
    s32 i, j;
    for (i = 0; i <= 64; i++) for (j = 0; j < 4; j++) { const u8 *a = LEAKC[i >> 3], *b = LEAKC[i >> 3 < 8 ? (i >> 3) + 1 : 8]; k->leakc[4 * i + j] = (u8)(a[j] + (b[j] - a[j]) * (i & 7) / 8); }
    k->lk_edge = s->top ? 3 : (s32)(rnd(k) >> 30);                                         /* 0 left 1 right 2 left 3 top */
    k->lk_deep = (s->leak > 1 ? 44 : 30) + (s32)(rnd(k) >> 28);                            /* depth in 1/256 of the width */
    k->lk_amp = s->leak > 1 ? 256 : 210;
    k->lk_pos = (s32)(rnd(k) >> 24);
    for (i = 0; i < 34; i++) k->lk_n[i] = (u8)(rnd(k) >> 24);
}
static s32 wave(const u8 *n, s32 v, s32 steps)                                             /* smooth random line; v 0..256 */
{
    s32 p = v * steps, i = p >> 8, f = p & 255; f = f * f * (768 - 2 * f) >> 16; return n[i] + ((n[i + 1] - n[i]) * f >> 8);
}
static s32 leak_at(const struct work *k, s32 u, s32 v)                                     /* u, v 0..256 in the picture -> 0..256 */
{
    s32 d = k->lk_edge == 3 ? v : k->lk_edge == 1 ? 256 - u : u, l = k->lk_edge == 3 ? u : v, a, deep, q, t;
    if (d > 190) return 0;                                                                 /* nothing reaches further, see lk_deep */
    a = l - k->lk_pos; if (a < 0) a = -a;                                                  /* brightest at one place of the edge */
    a = 256 - (a * a >> 7); if (a < 56) a = 56;
    deep = k->lk_deep * (110 + (wave(k->lk_n, l, 3) * 3 >> 2) + (wave(k->lk_n + 8, l, 9) >> 3)) >> 8; deep = deep * (128 + (a >> 1)) >> 8;
    q = d * 256 / (deep + 1); if (q >= 512) return 0;                                      /* 256 = half strength */
    q = 256 - (q >> 1); t = (q * q >> 8) * (768 - 2 * q) >> 8; if (t > 256) t = 256;
    return t * a >> 8;
}

/* ------------------------------------------------------------------ one row of corners */
struct job { struct work *k; const struct set *s; const struct pic *view; s32 w, h, cw, n; u32 sm, sv, su, iv; };
static void job_steps(struct job *j)                                                       /* steps from corner to corner, 16 fraction bits */
{
    u32 d = (u32)j->cw * 2, a = (u32)(j->w / 32), b = (u32)(j->h / 32);
    j->sm = udiv(d * (u32)j->k->hw << 16, (u32)j->w); j->sv = udiv(d * (u32)j->view->w << 12, (u32)j->w); j->su = udiv(d << 24, (u32)j->w); j->iv = udiv(256u << 15, a * a + b * b);
}
static void row(const struct job *j, s32 line, struct corner *o)
{
    struct work *k = j->k; const struct set *s = j->s; const struct pic *v = j->view; s32 i, y0 = (s32)udiv((u32)line << 8, (u32)j->h), dy = (2 * line - j->h) / 32, dx = -j->w / 2, power = k->power;
    s32 ky = (s32)udiv((u32)line * (u32)v->h, (u32)j->h), fy = (s32)udiv((u32)line * (u32)k->hh << 8, (u32)j->h), leaky = s->leak && (k->lk_edge != 3 || y0 < 190); const u32 *vl;
    if (ky > v->h - 1) ky = v->h - 1;
    vl = v->at + ky * v->line;
    for (i = 0; i < j->n; i++, dx += j->cw * 2) {
        s32 a, ca = 0, g = 256, gain = 256, cg = 256, cb = 0, cr = 0, t, kx = (s32)((u32)i * j->sv >> 12), ym, fx = (s32)((u32)i * j->sm >> 8);
        u32 p, q; if (kx > v->w - 4) kx = v->w - 4;
        if (s->vig) {                                                                      /* like a simple lens: the corners fall off softly */
            s32 x = dx >> 4, r = (s32)((u32)(x * x + dy * dy) * j->iv >> 15); r = r * (r + 96) / 352; g -= r * (s->vig > 1 ? 150 : 88) >> 8;
        }
        if (s->glow) { t = at(k->glow, k->gw, k->gh, fx >> 2, fy >> 2) * power >> 8; gain = 256 - (t * (s->glow > 1 ? 120 : 72) >> 8); }      /* soft glow: wide, neutral */
        if (s->hal || leaky) {
            p = vl[kx >> 1]; q = vl[(kx >> 1) + 1]; ym = (s32)((p & 255) + (p >> 16 & 255) + (q & 255) + (q >> 16 & 255)) >> 2;
            if (s->hal) {                                                                  /* red ring; not on the bright place itself */
                t = at(k->hal, k->hw, k->hh, fx, fy) * 3 + at(k->glow, k->gw, k->gh, fx >> 2, fy >> 2) * 2; t = (t >> 2) * power >> 8;
                if (t > 1) {
                    t = t * (s->hal > 1 ? 560 : 330) >> 8; if (t > 235) t = 235;
                    ca = t * (255 - ym) >> 8; ca = ca * 225 >> 8; gain = gain * (256 - (t * 84 >> 8)) >> 8; cg = 256 - ca; cb = 100 * ca; cr = 208 * ca;
                }
            }
            if (leaky && (t = leak_at(k, (s32)((u32)i * j->su >> 16), y0)) > 3) {
                const u8 *c; t = t * k->lk_amp >> 10; c = k->leakc + 4 * t;
                ca = c[1] * (330 - ym) >> 8; if (ca > c[1]) ca = c[1];                     /* bright places keep part of their own colour */
                gain = gain * (256 - c[0]) >> 8; cg = cg * (256 - ca) >> 8; cb = (cb * (256 - ca) >> 8) + c[2] * ca; cr = (cr * (256 - ca) >> 8) + c[3] * ca;
            }
        }
        a = 255 * (256 - gain); gain = gain * g >> 8;
        a &= ~127; cb = (cb + 64) & ~127; cr = (cr + 64) & ~127;                           /* half steps: the packed differences divide without rest */
        o[i].gain = (u32)gain << 23 | (u32)cg << 7; o[i].y = (u32)a << 16 | (u32)a; o[i].c = ((u32)cb << 16) + (u32)cr;
    }
}

/* ------------------------------------------------------------------ kernels */
#define PLAIN 0x80008000u                                  /* gain word of a corner where nothing is to be done */
#ifdef PC_TEST
static void light(u32 *b, const struct corner *c, s32 cells, s32 sh)                         /* a run of cells of 1 << sh words */
{
    for (; cells--; c++) {
        u32 g = c->gain, y = c->y, k = c->c, dg = (u32)((s32)(c[1].gain - g) >> sh), dy = (u32)((s32)(c[1].y - y) >> sh), dk = (u32)((s32)(c[1].c - k) >> sh);
        if (g == PLAIN && c[1].gain == PLAIN) { b += 1 << sh; continue; }
        for (s32 n = 1 << sh; n; n--) {
            u32 w = *b, a = (w & M) * (g >> 23) + y, q = (w >> 8 & M) * (g << 16 >> 23) + k;
            *b++ = (a >> 8 & M) | (q & ~M); g += dg; y += dy; k += dk;
        }
    }
}
static void down(struct corner *a, const struct corner *d, s32 n) { for (; n--; a++, d++) { a->gain += d->gain; a->y += d->y; a->c += d->c; } }
#else
#define ONEL " ldr r10, [r0]\n mov lr, r4, lsr #23\n and r11, r10, r2\n and r12, r2, r10, lsr #8\n mla r11, lr, r11, r5\n mov lr, r4, lsl #16\n mov lr, lr, lsr #23\n add r4, r4, r7\n" \
             " mla r12, lr, r12, r6\n and r11, r2, r11, lsr #8\n add r5, r5, r8\n add r6, r6, r9\n bic r12, r12, r2\n orr r11, r11, r12\n str r11, [r0], #4\n"
void light(u32 *b, const struct corner *c, s32 cells, s32 sh);
void down(struct corner *a, const struct corner *d, s32 n);
__asm__(".text\n .align 2\n .global light\n .type light, %function\nlight:\n push {r2-r11, lr}\n mov r2, #255\n orr r2, r2, r2, lsl #16\n"
        "1: ldmia r1, {r4-r9}\n add r1, r1, #12\n ldr r3, [sp, #4]\n mov r11, #0x80000000\n orr r11, r11, #0x8000\n cmp r4, r11\n cmpeq r7, r11\n mov r12, #1\n mov r12, r12, lsl r3\n addeq r0, r0, r12, lsl #2\n beq 3f\n"
        " sub r7, r7, r4\n sub r8, r8, r5\n sub r9, r9, r6\n mov r7, r7, asr r3\n mov r8, r8, asr r3\n mov r9, r9, asr r3\n mov r3, r12\n"
        "2:" ONEL ONEL " subs r3, r3, #2\n bgt 2b\n"
        "3: ldr r3, [sp]\n subs r3, r3, #1\n str r3, [sp]\n bgt 1b\n pop {r2-r11, pc}\n"
        " .global down\n .type down, %function\ndown:\n push {r4-r11, lr}\n"
        "1: ldmia r0, {r3-r8}\n ldmia r1!, {r9-r12, lr}\n add r3, r3, r9\n add r4, r4, r10\n add r5, r5, r11\n add r6, r6, r12\n ldr r9, [r1], #4\n add r7, r7, lr\n add r8, r8, r9\n stmia r0!, {r3-r8}\n subs r2, r2, #2\n bgt 1b\n pop {r4-r11, pc}\n");
#endif
#ifdef PC_TEST
static void grain2(u32 *b, s32 n, const u8 *z, const u8 *tone)                              /* one noise value for two pixels; n is a multiple of 4 */
{
    do { u32 w = *b; const u8 *t = tone + (*z++ << 8); *b++ = (w & ~M) | t[w & 255] | (u32)t[w >> 16 & 255] << 16; } while (--n);
}
#else
/* the same by hand: 4 words = 8 pixels in 43 instructions; r0 words, r1 count, r2 noise bytes (any address), r3 table */
#define ONE(w) "ldrb r9, [r2], #1\n and r10, " w ", r12\n eor " w ", " w ", r10\n and r11, r10, #255\n add r9, r3, r9, lsl #8\n ldrb r11, [r9, r11]\n ldrb r9, [r9, r10, lsr #16]\n orr " w ", " w ", r11\n orr " w ", " w ", r9, lsl #16\n"
void grain2(u32 *b, s32 n, const u8 *z, const u8 *tone);
__asm__(".text\n .align 2\n .global grain2\n .type grain2, %function\ngrain2:\n push {r4-r11, lr}\n mov r12, #255\n orr r12, r12, r12, lsl #16\n"
        "1: ldmia r0, {r4-r7}\n" ONE("r4") ONE("r5") ONE("r6") ONE("r7") " stmia r0!, {r4-r7}\n subs r1, r1, #4\n bgt 1b\n pop {r4-r11, pc}\n");
#endif
#ifdef PC_TEST
static void grain1(u32 *b, s32 n, const u8 *z, const u8 *tone)                              /* small pictures: one value for each pixel; n multiple of 4, at most 64 */
{
    do { u32 w = *b; const u8 *q = tone + (z[0] << 8), *t = tone + (z[1] << 8); z += 2; *b++ = (w & ~M) | t[w & 255] | (u32)q[w >> 16 & 255] << 16; } while (--n);
}
#else
#define ONEP(w) " ldrb lr, [r2], #1\n ldrb r9, [r2], #1\n and r10, " w ", r12\n eor " w ", " w ", r10\n and r11, r10, #255\n add r9, r3, r9, lsl #8\n ldrb r11, [r9, r11]\n add lr, r3, lr, lsl #8\n" \
                " ldrb lr, [lr, r10, lsr #16]\n orr " w ", " w ", r11\n orr " w ", " w ", lr, lsl #16\n"
void grain1(u32 *b, s32 n, const u8 *z, const u8 *tone);
__asm__(".text\n .align 2\n .global grain1\n .type grain1, %function\ngrain1:\n push {r4-r11, lr}\n mov r12, #255\n orr r12, r12, r12, lsl #16\n"
        "1: ldmia r0, {r4-r7}\n" ONEP("r4") ONEP("r5") ONEP("r6") ONEP("r7") " stmia r0!, {r4-r7}\n subs r1, r1, #4\n bgt 1b\n pop {r4-r11, pc}\n");
#endif
#ifdef PC_TEST
static void old2(u32 *b, s32 n, const u8 *z, const u8 *tone, const u32 *cast, u32 cg)       /* expired film: also less colour and a cast by brightness; n multiple of 4 */
{
    do {
        u32 w = *b, c = (w >> 8 & M) * cg + cast[w >> 3 & 31]; const u8 *t = tone + (*z++ << 8);
        *b++ = (c & ~M) | t[w & 255] | (u32)t[w >> 16 & 255] << 16;
    } while (--n);
}
#else
#define ONEO(w) " and r11, r12, " w ", lsr #8\n and r10, " w ", r12\n and lr, " w ", #0xF8\n ldrb r9, [r2], #1\n ldr lr, [r8, lr, lsr #1]\n add r9, r3, r9, lsl #8\n mla " w ", r6, r11, lr\n" \
                " and r11, r10, #255\n ldrb r11, [r9, r11]\n ldrb r9, [r9, r10, lsr #16]\n bic " w ", " w ", r12\n orr " w ", " w ", r11\n orr " w ", " w ", r9, lsl #16\n"
void old2(u32 *b, s32 n, const u8 *z, const u8 *tone, const u32 *cast, u32 cg);
__asm__(".text\n .align 2\n .global old2\n .type old2, %function\nold2:\n push {r4-r11, lr}\n ldr r8, [sp, #36]\n ldr r6, [sp, #40]\n mov r12, #255\n orr r12, r12, r12, lsl #16\n"
        "1: ldmia r0, {r4, r5}\n" ONEO("r4") ONEO("r5") " stmia r0!, {r4, r5}\n ldmia r0, {r4, r5}\n" ONEO("r4") ONEO("r5") " stmia r0!, {r4, r5}\n subs r1, r1, #4\n bgt 1b\n pop {r4-r11, pc}\n");
#endif

/* ------------------------------------------------------------------ one picture */
static void fx_picture(struct work *k, const struct set *s, const struct pic *p, const struct pic *view)
{
    s32 cs = p->w >= 2800 ? 3 : 2, cw = 1 << cs, ch = 2 << cs, vs = cs + 1, words = p->w >> 1, y, i, l, q;
    struct job j = { k, s, view, p->w, p->h, cw, (words + cw - 1) / cw + 1, 0, 0, 0, 0 };
    s32 lit = s->leak || s->hal || s->vig || s->glow, toned = s->grain || s->old, ox = (s32)(rnd(k) >> 23), oy = (s32)(rnd(k) >> 23);
    if (lit) { job_steps(&j); row(&j, 0, k->nxt); }
    for (y = 0; y < p->h; y += ch) {
        s32 lines = p->h - y < ch ? p->h - y : ch, first = 0, last = -1;                   /* corners first .. last have something to do */
        if (lit) {
            for (i = 0; i < j.n; i++) k->cur[i] = k->nxt[i];
            row(&j, y + ch < p->h ? y + ch : p->h, k->nxt);
            for (i = 0; i < j.n; i++) {
                struct corner *a = k->cur + i, *b = k->nxt + i, *d = k->step + i;
                d->gain = (u32)((s32)(b->gain - a->gain) >> vs); d->y = (u32)((s32)(b->y - a->y) >> vs); d->c = (u32)((s32)(b->c - a->c) >> vs);
                if (a->gain != PLAIN || b->gain != PLAIN) { if (last < 0) first = i ? i - 1 : 0; last = i + 1 < j.n ? i + 1 : i; }
            }
        }
        for (i = 0; i < words; i += PIECE) {                                               /* 256 pixels wide and ch lines high: all of it stays in the cache */
            s32 n = words - i < PIECE ? words - i : PIECE, c = i >> cs, e = c + ((n + cw - 1) >> cs), f = c < first ? first : c, m = 0;
            if (e > last) e = last;
            if (f < e) { m = e - f; for (q = 0; q <= m; q++) k->loc[q] = k->cur[f + q]; }
            for (l = 0; l < lines; l++) {
                u32 *at_ = p->at + (y + l) * p->line + i;
                for (q = 0; q < n; q += 8) get8(k->buf + q, at_ + q);
                if (m) { light(k->buf + ((f - c) << cs), k->loc, m, cs); down(k->loc, k->step + f, (m + 2) & ~1); }
                if (toned) {
                    const u8 *z = k->noise + ((y + l + oy) & (NH - 1)) * (NW + PIECE);
                    if (s->old) old2(k->buf, n, z + ((ox + i) & (NW - 1)), k->tone, k->cast, k->cgain);
                    else if (cs == 3) grain2(k->buf, n, z + ((ox + i) & (NW - 1)), k->tone);
                    else for (q = 0; q < n; q += 64) grain1(k->buf + q, n - q < 64 ? n - q : 64, z + ((ox + 2 * (i + q)) & (NW - 1)), k->tone);
                }
                for (q = 0; q < n; q += 8) put8(at_ + q, k->buf + q);
            }
            FX_PAUSE(k);
        }
    }
}

/* thumbnail out of the finished preview: 160 wide in memory, the picture (tw x th) in its middle */
static void fx_thumb(const struct pic *v, u32 *t, s32 tw, s32 th)
{
    s32 x, y, i, off = (160 - tw) >> 2, fx = (s32)udiv((u32)v->w, (u32)tw) >> 1, fy = (s32)udiv((u32)v->h, (u32)th), top = fy > 4 ? fy / 2 - 2 : 0;      /* fx in words */
    for (y = 0; y < th; y++) for (x = 0; x < tw >> 1; x++) {
        s32 l = (s32)udiv((u32)(y * v->h), (u32)th) + top; const u32 *a = v->at + (l > v->h - 4 ? v->h - 4 : l) * v->line + (udiv((u32)(x * 2 * v->w), (u32)tw) >> 1); u32 yl = 0, yr = 0, b = 0, r = 0;
        for (i = 0; i < 4; i++, a += v->line) {
            u32 p = a[0], q = a[fx]; yl += (p & 255) + (p >> 16 & 255); yr += (q & 255) + (q >> 16 & 255); b += (p >> 24) + (q >> 24); r += (p >> 8 & 255) + (q >> 8 & 255);
        }
        t[y * 80 + off + x] = b >> 3 << 24 | yl >> 3 << 16 | r >> 3 << 8 | yr >> 3;
    }
}

/* the photo: strength of the grain follows the size of the picture; not static and not inline, so that the tests can put the PC build in its place */
__attribute__((noinline)) void fx_photo(struct work *k, const struct set *s, const struct pic *main_, const struct pic *view, u32 *thumb, s32 tw, s32 th)
{
    static const u8 AMP[3][2] = { {0,0}, {130,96}, {235,180} };
    s32 amp = AMP[s->grain > 2 ? 2 : s->grain][s->size & 1], l = s->size != 0, o = s->old != 0;    /* o: a value of the noise stands for two pixels side by side also in small pictures, see old2 */
    if (s->old) amp += 60;
    if (amp > 255) amp = 255;
    k->rnd = s->seed * 2654435761u + 12345; rnd(k); rnd(k);
    if (s->leak) leak_make(k, s);
    if (s->hal || s->glow) spots(k, view, s); else { k->hw = k->hh = k->gw = k->gh = 2; k->power = 256; }
    if (s->grain || s->old) { if (main_->w >= 2800) noise_make(k, s->size ? 8 : 2, s->size ? 2 : 0); else noise_make(k, l ? 3 + o : 1, l ? 3 - 2 * o : 1 - o); tone_make(k, s, amp); }
    fx_picture(k, s, main_, view);
    if (main_->w >= 2800) { if (s->grain || s->old) { noise_make(k, l, l && !o); tone_make(k, s, s->size ? amp * 3 / 4 : amp / 2); } }
    fx_picture(k, s, view, view);
    fx_thumb(view, thumb, tw, th);
}
#ifdef PC_TEST
#define OUT __declspec(dllexport)
OUT void fx_pc(void *k, const struct set *s, const struct pic *m, const struct pic *v, u32 *t, s32 tw, s32 th) { fx_photo(k, s, m, v, t, tw, th); }
OUT u32 fx_size(void) { return sizeof(struct work); }
#endif
