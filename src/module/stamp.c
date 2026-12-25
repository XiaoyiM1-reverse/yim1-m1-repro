/* The date in the photo as cameras for film printed it: '26 12 22, seven segment digits of orange-red light with a soft glow, at the lower
 * right of the picture as the viewer sees it.  Off unless the settings word says "DATE".
 *
 * When: the photo encoder's task has got the message that a photo is developed; image processor and scaler have written their last word into
 * main picture, preview and thumbnail and are not started again for this set of memory before the encoder gives it back (notes/later_date.md, 2 and 2b).
 * 121AD4 calls the function that makes the JPEG file; we come first.  Only photos taken with the sensor get a date: a RAW file developed in
 * playback comes here too, but has no set-up at +118C; everything else (own recorder, HDR, panorama, edits, movies, time lapse) goes other ways.
 * Where: the photo's record names the three pictures; one word = two pixels: Cb, Y left, Cr, Y right.  Not cached, the JPEG hardware reads it.
 * What: the time and the orientation that go into this photo's EXIF data.
 *
 * How: the line is put together once as a map of distances to the nearest bar (stamp_data.h), 21 points for the height of a digit; every place
 * of the box looks up its distance in the map, the distance gives the light.  The three pictures differ only in the scale. */
#include "xh.h"
#include "stamp_data.h"

#define STAMP_WORD MEM32(0xC141108C)                     /* property 5C of the settings store: nothing official uses it */
#define STAMP_ITEM 0x8200001Fu                           /* 52AAD4[5C], for store_item() */
#define STAMP_ON 0x45544144u                             /* "DATE" */

#define UNIT 79u                                         /* one point = UNIT / 65536 of the picture's short side: digits 2.5 % high */
#define RIGHT 50                                         /* points from the last digit to the edge: 6 % */
#define BOTTOM 44
#define SLANT 7000                                       /* the digits lean by 7000 / 65536 */
#define PAD 4                                            /* empty columns for the lean */
#define WIDE (TICK + 5 * PITCH + DIGIT_W + 2 * GROUP)
#define COLS ((WIDE + 2 * (REACH + PAD) + 1 + 3) & ~3)      /* whole words */
#define ROWS (DIGIT_H + 2 * REACH + 1)
#define CELLS 496                                        /* in a line of the box; 8160 x 6120 needs 488 */

extern void date_fields(u32 seconds, u16 *f);            /* 10F0E4, as for the EXIF data: year, month, day, hour, minute, second; 0: clock not set */

u32 stamp_on(void) { return roll_on() ? !!(ROLL & R_DATE) : STAMP_WORD == STAMP_ON; }          /* a film roll has its own switch */

/* A photo reaches the encoder up to some seconds after the shutter (RAW + JPEG, burst), and by then the switch may have been tapped or
 * the next photo taken.  What counts is what was wanted at the exposure of each photo: date, 3:4 part. */
#define SHOTS 16u                                        /* at most 5 were under way in the simulator; one that falls out of the list goes by the switch as it is then */
static volatile struct { u32 info, how; } shots[SHOTS];  /* address of the photo's data, WITH_... */
static volatile u32 shot;

void stamp_shot(u32 info)                                /* the exposure has begun; in the task that writes its time and orientation */
{
    u32 k;
    for (k = 0; k < SHOTS; k++)
        if (shots[k].info == info)                       /* a photo that is on the card had the same place in memory */
            shots[k].info = 0;
    k = shot++ % SHOTS;
    shots[k].how = (stamp_on() ? WITH_DATE : 0) | (crop_on() ? WITH_CROP : 0) | two_exposed() | fx_exposed();
    shots[k].info = info;
}

u32 stamp_wanted(u32 info)
{
    u32 k;
    for (k = 0; k < SHOTS; k++)
        if (shots[k].info == info)
            return shots[k].how;
    return stamp_on() ? WITH_DATE : 0;                   /* the exposure was before the module came */
}

/* ---------------------------------------------------------------------------------------------------------------- map */
static void put(u8 *to, const u8 *bar, u32 w, u32 h, u32 turn)             /* turn: 1 left-right, 2 top-bottom; the nearest bar counts */
{
    s32 dx = turn & 1 ? -1 : 1, dy = (turn & 2 ? -(s32)w : (s32)w) - dx * (s32)w;
    u32 x, v;
    bar += (turn & 1 ? w - 1 : 0) + (turn & 2 ? (h - 1) * w : 0);
    for (; h; h--, to += COLS, bar += dy)
        for (x = 0; x < w; x++, bar += dx)
            if ((v = *bar) < to[x])
                to[x] = (u8)v;
}

#define MAP(b) &b[0][0], sizeof b[0], sizeof b / sizeof b[0]
#define AT(x, y) ((y) * COLS + (x))
static const struct { const u8 *map; u8 w, h; u16 at; u32 turn; } bars[7] = {
    {MAP(bar_top), AT(0, 0), 0}, {MAP(bar_left), AT(DIGIT_W - 3, 0), 1}, {MAP(bar_left), AT(DIGIT_W - 3, DIGIT_H - 10), 3},
    {MAP(bar_top), AT(0, DIGIT_H - 3), 2}, {MAP(bar_left), AT(0, DIGIT_H - 10), 2}, {MAP(bar_left), AT(0, 0), 0}, {MAP(bar_mid), AT(0, 9), 0}};

static void write_date(u32 *map, const u16 *f)
{
    u8 *to = (u8 *)map + PAD;                              /* the bars bring their own border of REACH points */
    u32 i, k, n, ten, q;
    for (i = 0; i < COLS * ROWS / 4; i++)
        map[i] = 0xFFFFFFFF;
    put(to, MAP(bar_mark), 0);
    to += TICK;
    for (i = 0; i < 3; i++, to += GROUP) {
        for (n = f[i]; n >= 100; n -= 100)
            ;
        for (ten = 0; n >= 10; n -= 10)
            ten++;
        for (q = 0; q < 2; q++, to += PITCH)
            if (q || ten || !i)                          /* '27  1  5: the place of the ten stays empty, as on film */
                for (k = 0; k < 7; k++)
                    if (lit[q ? n : ten] >> k & 1)
                        put(to + bars[k].at, bars[k].map, bars[k].w, bars[k].h, bars[k].turn);
    }
}

/* the distances along a stored line; c = place across, 16.16 points */
#define M 0x00FF00FFu
static void cut(u32 *line, const u32 *map, s32 c, u32 turned)
{
    u32 i, a, b, f = (u32)c >> 8 & 255;
    u8 *to = (u8 *)line;
    const u8 *m = (const u8 *)map;
    if (!turned) {
        map += (c >> 16) * (COLS / 4);
        for (i = 0; i < COLS / 4; i++) {                 /* four columns at a time */
            a = map[i], b = map[i + COLS / 4];
            line[i] = (((a & M) * (256 - f) + (b & M) * f) >> 8 & M) | (((a >> 8 & M) * (256 - f) + (b >> 8 & M) * f) & ~M);
        }
        return;
    }
    for (c -= SLANT * (ROWS - 1) / 2, i = 0; i < ROWS; i++, c += SLANT, m += COLS) {
        a = m[c >> 16];
        to[i] = (u8)((a * 256 + (m[(c >> 16) + 1] - a) * ((u32)c >> 8 & 255)) >> 8);
    }
}

/* -------------------------------------------------------------------------------------------------------------- light */
/* A word of the picture under a light (brightness | colour << 16).  Brightness goes up by a share of what is missing to white; the colour is drawn
 * towards orange-red on black (Cb 63, Cr 217) ... pale yellow on white (Cb 84, Cr 146).  m = M in a register that the compiler does not take apart. */
static inline u32 tint(u32 w, u32 c, u32 m)              /* both colour bytes at once, in their places */
{
    u32 t = (0x3F00D900u + (w & 255) * ((21u << 16) - 71)) >> 8 & m;
    return ((w >> 8 & m) * (256 - c) + t * c) & ~m;
}

static inline u32 mask(void)
{
    u32 m = M;
    __asm__("" : "+r"(m));
    return m;
}

static inline u32 at(const u8 *line, s32 q)              /* light at the place q (16.16) of the line */
{
    u32 a;
    line += q >> 16;
    a = line[0];
    return light[(a * 256 + (line[1] - a) * ((u32)q >> 8 & 255)) >> 9];
}

static inline void eight(volatile u32 *to, const volatile u32 *from)       /* in one go: the picture is not cached, the bus likes that */
{
    __asm__ volatile("ldmia %1, {r4-r10, r12}\n stmia %0, {r4-r10, r12}" :: "r"(to), "r"(from)
                     : "r4", "r5", "r6", "r7", "r8", "r9", "r10", "r12", "memory");
}

/* the loops stand alone so that the compiler keeps everything in registers */
#define ALONE static __attribute__((noinline)) void

ALONE walk(u32 *cell, u32 cells, const u8 *line, s32 q, s32 dx)
{
    for (; cells; cells--, q += dx)
        *cell++ = at(line, q);
}

ALONE walk_n(u32 *cell, u32 cells, const u8 *line, s32 q, s32 dx, u32 n, u32 end)          /* n places for a pixel, some of them beside the map */
{
    u32 k, a;
    for (; cells; cells--) {
        a = *cell;
        for (k = n; k; k--, q += dx)
            if ((u32)q < end)
                a += at(line, q);
        *cell++ = a;
    }
}

ALONE pairs(volatile u32 *to, const u32 *cell, u32 groups)                 /* one light for two pixels */
{
    u32 buf[8], *p, a, w, y, m = mask();
    for (; groups; groups--, to += 8) {
        eight(buf, to);
        for (p = buf; p < buf + 8; p++)
            if ((a = *cell++)) {
                w = *p, y = w & m;
                *p = (y + ((m - y) * (a & 255) >> 8 & m)) | tint(w, a >> 16, m);
            }
        eight(to, buf);
    }
}

ALONE pixels(volatile u32 *to, const u32 *cell, u32 groups, u32 part)      /* every pixel its own; colour from the mean */
{
    u32 buf[8], *p, a, b, w, y, m = mask();
    for (; groups; groups--, to += 8) {
        eight(buf, to);
        for (p = buf; p < buf + 8; p++) {
            a = *cell++, b = *cell++;
            if (!(a | b))
                continue;
            if (part) {
                a = (a & 0xFFFF) * part >> 16 | ((a >> 16) * part & 0xFFFF0000);
                b = (b & 0xFFFF) * part >> 16 | ((b >> 16) * part & 0xFFFF0000);
            }
            w = *p, y = w & m;
            y += ((255 - (y >> 16)) * (a & 255) >> 8 << 16) + ((255 - (y & 255)) * (b & 255) >> 8);
            *p = y | tint(w, (a + b) >> 17, m);
        }
        eight(to, buf);
    }
}

static u32 ratio(u32 d)                                  /* FFFFFFFF / d */
{
    u32 q = 0, r = 0, i;
    for (i = 0; i < 32; i++) {
        r = r << 1 | 1;
        q <<= 1;
        if (r >= d) {
            r -= d;
            q |= 1;
        }
    }
    return q;
}

/* pic = {address, 2, 0, width, height}; wide = pixels from line to line, the picture is in the middle of them; how = 1, 3, 6, 8 as in the EXIF
 * data: the viewer's right and lower edge are the right and lower, left and upper, upper and right, lower and left edge of the stored picture. */
static void print(const volatile u32 *pic, u32 wide, const u32 *map, u32 how)
{
    u32 cell[CELLS], ends[COLS / 4 + 8], *line = ends + 4, w = pic[3], h = pic[4], turned = how >= 6, unit, step, fine, n, cells, x0, x1, y0, y1, i, a, hit = 0;
    s32 along, across, dx, dy, c;
    volatile u32 *row;
    if (pic[1] != 2 || pic[2] || (wide | h) > 0x1FFF || w > wide || w < 80 || h < 80 || ((w | wide) & 3) || (pic[0] & 3) ||
        pic[0] - 0x44625800u > 0x18BDE400u - 2 * wide * h)
        return;                                          /* not what we know: 4:2:2 in the work area of the photos */
    unit = (w < h ? w : h) * UNIT;                       /* pixels in a point, 16.16 */
    step = ratio(unit);                                  /* points in a pixel, 16.16 */
    fine = step > 24576;                                 /* a place in the map for every pixel or, in a big picture, for two of them */
    n = fine ? ((step + 0x8000) >> 17) + 1 : 1;          /* very small picture: the mean of n x n places */

    /* the box: pixels between the viewer's edges and the light; along, across: place in the map at those edges */
    x0 = (RIGHT - REACH) * unit >> 16, x1 = ((RIGHT + WIDE + REACH) * unit >> 16) + 1, along = (RIGHT + WIDE + REACH + PAD) << 16;
    y0 = (BOTTOM - REACH) * unit >> 16, y1 = ((BOTTOM + DIGIT_H + REACH) * unit >> 16) + 1, across = (BOTTOM + DIGIT_H + REACH) << 16;
    if (turned)
        a = x0, x0 = y0, y0 = a, a = x1, x1 = y1, y1 = a, c = along, along = across, across = c;
    /* the same in the stored picture, places now for its corner x0, y0 */
    dy = (s32)ratio(unit * n);
    dx = fine ? dy : 2 * dy;
    if (how == 1 || how == 6)
        a = x0, x0 = (w - x1) & ~1u, x1 = w - a, along -= (s32)((w - x0) * step);
    else
        x0 &= ~1u, along -= (s32)(x0 * step), dx = -dx;
    if (how == 1 || how == 8)
        a = y0, y0 = h - y1, y1 = h - a, across -= (s32)((h - y0) * step);
    else
        across -= (s32)(y0 * step), dy = -dy;
    along += dx / 2;
    across += dy / 2;
    x1 = (x1 - x0 + 15) >> 4;                            /* groups of 16 pixels = 8 words; a few pixels more do no harm */
    cells = x1 * (fine ? 16 : 8);
    if (cells > CELLS)
        return;

    for (i = 0; i < COLS / 4 + 8; i++)                   /* no light before and behind the map: groups of 16 pixels reach a little further */
        ends[i] = 0xFFFFFFFF;
    row = (volatile u32 *)(pic[0] + 2 * wide * y0 + (wide - w)) + (x0 >> 1);
    for (; y0 < y1; y0++, row += wide >> 1) {
        if (n > 1)
            for (i = 0; i < cells; i++)
                cell[i] = 0;
        if (step < 12000 && y0 & 1 && hit) {             /* 50 million pixels: two lines alike */
            across += dy;
            goto draw;
        }
        for (i = hit = 0; i < n; i++, across += dy) {
            if ((turned ? (u32)across - (2 << 16) : (u32)across) >= (u32)(turned ? WIDE + 2 * (REACH + PAD) - 4 : ROWS - 1) << 16)
                continue;                                /* beside the map */
            hit = 1;
            cut(line, map, across, turned);
            c = turned ? along : along + (((across >> 8) - (ROWS - 1) * 128) * SLANT >> 8);
            if (n == 1)
                walk(cell, cells, (u8 *)line, c, dx);
            else
                walk_n(cell, cells, (u8 *)line, c, dx, n, (u32)(turned ? ROWS - 1 : COLS - 1) << 16);
        }
        if (!hit)
            continue;
draw:
        if (fine)
            pixels(row, cell, x1, n > 1 ? ratio(n * n) >> 16 : 0);
        else
            pairs(row, cell, x1);
    }
}

/* ------------------------------------------------------------------------------------------------------------- photo */
static u32 date_of(u32 info, u32 *map)                   /* data of the exposure: +0 seconds; 0 = the clock is not set */
{
    u16 f[6];
    date_fields(MEM32(info), f);
    if (!f[0] || !f[1] || f[1] > 12 || !f[2] || f[2] > 31)
        return 0;
    write_date(map, f);
    return 1;
}
static u32 turned_by(u32 how) { return how == 3 || how == 6 || how == 8 ? how : 1; }

void stamp_photo(const volatile u8 *rec)                 /* photo encoder's task, just before the JPEG file is made; rec = photo's record */
{
    u32 map[COLS * ROWS / 4];
    u32 info = MEM32(rec + 0xA50), how;                  /* +B2C orientation */
    if (!info || !(stamp_wanted(info) & WITH_DATE) || !MEM32(rec + 0x118C) || !date_of(info, map))         /* +118C: set-up of the sensor's photos */
        return;
    how = turned_by(MEM32(info + 0xB2C));
    print((const volatile u32 *)(rec + 0xBF0), MEM32(rec + 0xC04), map, how);          /* main picture: its line is longer when only the 3:4 part is wanted */
    print((const volatile u32 *)(rec + 0xC70), MEM32(rec + 0xC7C), map, how);          /* preview */
    print((const volatile u32 *)(rec + 0xCF0), 160, map, how);     /* thumbnail: always 160 x 120, square pictures with 20 empty pixels left and right */
}

void stamp_canvas(u32 info, u32 pic, u32 w, u32 h, u32 tilt)               /* two.c: the joined picture, as one */
{
    u32 map[COLS * ROWS / 4], p[5];
    p[0] = pic, p[1] = 2, p[2] = 0, p[3] = w, p[4] = h;
    if (date_of(info, map))
        print(p, w, map, turned_by(tilt));
}

/* ----------------------------------------------------------------------------------------------------------- the hook */
#define SAVE "push {r0-r3, r12, lr}\n"
#define BACK "pop {r0-r3, r12, lr}\n"
#define F(name) ".global " #name "\n" #name ": "
__asm__(".text\n"
        /* 121AD4, photo encoder: blne 121388; r3 = record of the photo, three more arguments on the stack; two_jpeg gives the official function all as
         * it was, and what comes back in r0-r3, r12 the caller cannot know: the call is not always made */
        F(stamp_v) SAVE "mov r0, r3\n bl fx_record\n ldr r0, [sp, #12]\n bl two_take\n ldr r0, [sp, #12]\n bl stamp_photo\n ldr r0, [sp, #12]\n bl half_enc\n" BACK "b two_jpeg\n"
        /* 11F5F0, at every exposure: bl C078C, which finds out the orientation; r5 = data of the photo */
        F(stamp_shot_v) SAVE "mov r0, r5\n bl stamp_shot\n" BACK "b shot_tilt\n");
extern void stamp_v(void), stamp_shot_v(void);

const struct { u32 at, old, op; void (*to)(void); } stamp_patches[] = {
    {0x11F5F0, 0xEBFE8465, 0xEB000000u, stamp_shot_v},
    {0x121AD4, 0x1BFFFE2B, 0x1B000000u, stamp_v},
};
#define N (sizeof stamp_patches / sizeof stamp_patches[0])

void stamp_install(void)                                 /* once, in the worker task */
{
    u32 k, at;
    for (k = 0; k < N; k++)
        if (MEM32(VIEW + stamp_patches[k].at) != stamp_patches[k].old)     /* another program, or done already */
            return;
    for (k = 0; k < SHOTS; k++)
        shots[k].info = 0;
    for (k = 0; k < N; k++) {                            /* each of the two is good for itself: no need to stop the other tasks */
        at = stamp_patches[k].at;
        MEM32(VIEW + at) = stamp_patches[k].op | (((u32)stamp_patches[k].to - at - 8) >> 2 & 0xFFFFFF);
        dcache_drop(at, at + 3);
    }
    icache_flush();
}
