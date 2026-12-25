/* Own screens for the film roll, for 2 in 1 and for the film effects.  Everything is drawn by the official screen task on request, with official fills and our own letters,
 * on plane 1 (the top one); the planes 2..4 are made transparent.  The live view goes on below, so measuring, focus and shutter stay official.
 *
 *   4000, 4001        own page objects in the free places 54 and 55 of the official page table: choose film / 2 in 1 / effects; the roll is finished
 *   132D9C            first word of the photo screen's message function: every key, dial, touch comes to photo_msg() first
 *   the photo screen  stays the current page during a roll; its three draw functions are ours then
 *   5A4B8, 5A530      blx r4 in the screen task: the photo page's own drawing is dropped during a roll
 *   37788             every packet for the picture plane passes here: the finder, a small live picture 3:4
 *   11FEB0            the picture that the camera shows after a photo: not during a roll
 *   12E260            how long the photo page shows a new photo: 0 during a roll
 *
 * Switching on fetches the program's data anew from the flash, but not the program and its constants: the draw functions stand in the data, so
 * pages_tick() puts them back. */
#include "xh.h"
#include "pages_data.h"
#ifdef HAVE_MTA
#include "../mta/mta_ui.h"
#include "../mta/mta_dev.h"
#endif

#define TABLE 0x0061BB10u                                /* official list of pages: 64 places, 54 used; the loops stop at the first 0 */
#define PLANES4 0xC09BD444u                              /* "1 2 3 4", a shared list of plane numbers */
#define TOUCHES MEM32(0xC142459C)                        /* official touch history: number of entries, ids, 16 bytes each {?, xy, ..} */
#define TOUCH_ID(i) MEM32(0xC14245A0 + 4 * (i))
#define TOUCH_XY(i) MEM32(0xC1424624 + 16 * (i))
#define BATTERY MEM32(0xC14010C4)                        /* 100, 80, 65, 50, 25, 0 */
/* the photo page draws its normal icons: no message, no special screen (the same questions as in 12A3EC) */
#define PLAIN (!MEM32(0xC15147B4) && !MEM8(0xC1514787) && MEM32(0xC15147C0) != 2)
#define PAGE_READY (MEM32(0xC09B7EE4) == 1 && PLAIN && !MEM32(0xC15147B8))          /* official test before PLAYBACK and REC, 309E34; the self-timer does not count */
#define LANGUAGE ((volatile const char *)0x5DE4C833)
#define PALETTE(t, v) MEM32(0xC150B9EC + 4 * ((v) + ((t) << 8)))

extern void plane_fill(u32 plane, u32 colour);           /* 14D730: a whole plane, colour = palette value - 14h */
extern s32 open_page(u32 ctx, u32 id);                   /* 14930C, user interface task */
extern void touch_forget(void);                          /* 14B544 */
extern void colour_set(u32 plane, u32 value, u32 r, u32 g, u32 b, u32 a);   /* 524A4: into the palette copies in memory */
extern s32 colour_load(u32 planes, u32 what);            /* 52564: hand the copies to the display interrupt */
extern s32 picture_packet(void *packet);                 /* 215EF0 */
extern void photo_draw(u32 arg);                         /* 12A3EC: the photo page as the official program draws it, messages too */

static u32 pages[2][0x44C / 4];                          /* our page objects */
static volatile u32 installed;
static volatile u32 tab, asking, half, full, finished, since, last, hidden, boxed, tapped;
static volatile u32 finger, moved;                       /* a finger has come down on one of our pages; it has gone away from there */
static volatile u32 counted;                             /* when the self-timer has counted last */
static volatile u32 drawn_roll, drawn_more, drawn_sheet, drawn_why, drawn_dump, window;
static volatile u32 dialled;                             /* the mode dial was turned and the photo page does not know it */

/* ------------------------------------------------------------------------------------------ drawing, only in the screen task */
static u32 plane;
static u8 *at;                                           /* pixels of the plane, not cached */
typedef const u8 tone[3];                                /* the three shades of a letter: palette values */
static tone WHITE = {C_WHITE1, C_WHITE2, C_WHITE}, GREY = {C_GREY1, C_GREY2, C_GREY}, DIM = {C_DIM1, C_DIM2, C_DIM}, GOLD = {C_AMBER1, C_AMBER2, C_AMBER},
            ON_GOLD = {C_AMBER2, C_AMBER1, C_BG};
#if HAVE_TWO
static tone ON_BLUE = {C_BLUE_W1, C_BLUE_W2, C_WHITE};
#endif

static void area(s32 x, s32 y, s32 w, s32 h, u32 v) { fill_rect(plane, (u32)x, (u32)y, (u32)w, (u32)h, (v - 0x14) & 0xFF); }

/* a letter or picture: 2 bits a pixel, packed or as runs; line = length of a line of the target */
static void bits(u32 from, u32 w, u32 h, u32 runs, volatile u8 *q, u32 line, const u8 *col)
{
    const u8 *s = dots + from;
    u32 n, x = 0, v = 0, k = 0, shade;
    for (n = w * h; n; n--) {
        if (runs) {                                      /* a byte: value, number - 1 */
            if (!k)
                k = (*s & 63u) + 1, v = *s++ >> 6;
            k--;
            shade = v;
        } else {                                         /* a byte: four pixels */
            if (!(k++ & 3))
                v = *s++;
            shade = v & 3;
            v >>= 2;
        }
        if (shade)
            *q = col[shade - 1];
        q++;
        if (++x == w)
            x = 0, q += line - w;
    }
}
#define PLACE(x, y) (at + 720 * (y) + (x)), 720u

#if HAVE_TWO
/* contact sheet: digit d as a byte 0..3 for every pixel */
void digit_shades(u32 d, u8 *to, u32 *w, u32 *h)
{
    static const u8 same[3] = {1, 2, 3};
    const struct pic *p = &pics[P_MID0 + d];
    *w = p->w, *h = p->h;
    bits(p->at, p->w, p->h, p->runs, to, p->w, same);
}
#endif
static void pic(u32 p, s32 x, s32 y, tone col) { bits(pics[p].at, pics[p].w, pics[p].h, pics[p].runs, PLACE(x, y), col); }
static const u16 *spell(u32 t) { return letters + words[t][LANGUAGE[0] == 'C' && LANGUAGE[1] == 'H' ? 0 : 1]; }
static s32 width(u32 t)
{
    s32 w = 0;
    const u16 *l = spell(t);
    for (; *l != 0xFFFF; l++)
        w += glyphs[*l].step;
    return w;
}
static s32 text(s32 x, s32 middle, u32 t, tone col)      /* returns where the next letter would stand */
{
    const u16 *l = spell(t);
    for (; *l != 0xFFFF; l++) {
        const struct glyph *g = &glyphs[*l];
        if (g->w)
            bits(g->at, g->w, g->h, g->runs, PLACE(x + g->x, middle + g->y), col);
        x += g->step;
    }
    return x;
}
static void centre(s32 x, s32 middle, u32 t, tone col) { text(x - width(t) / 2, middle, t, col); }
static s32 number(s32 x, s32 y, u32 n, u32 set, s32 step, tone col)        /* set = P_BIG0, P_MID0; returns the right edge */
{
    if (n > 9)
        pic(set + n / 10 % 10, x, y, col), x += step;
    pic(set + n % 10, x, y, col);
    return x + pics[set].w;
}
static void frame(s32 x, s32 y, s32 w, s32 h, s32 t, u32 v)
{
    area(x, y, w, t, v); area(x, y + h - t, w, t, v);
    area(x, y + t, t, h - 2 * t, v); area(x + w - t, y + t, t, h - 2 * t, v);
}
static void round4(s32 x, s32 y, s32 w, s32 h, u32 v)    /* corners back to the ground colour */
{
    static const u8 in[4] = {4, 2, 1, 1};
    s32 i, k;
    for (i = 0; i < 4; i++)
        for (k = 0; k < in[i]; k++) {
            at[720 * (y + i) + x + k] = (u8)v; at[720 * (y + i) + x + w - 1 - k] = (u8)v;
            at[720 * (y + h - 1 - i) + x + k] = (u8)v; at[720 * (y + h - 1 - i) + x + w - 1 - k] = (u8)v;
        }
}
static void cell(s32 x, s32 y, s32 w, s32 h, u32 t, u32 on)                 /* something to choose; t = text or, below 100 beyond the texts, a number */
{
    area(x, y, w, h, on ? C_BG : C_PANEL);
    if (on)
        frame(x, y, w, h, 3, C_AMBER);
    round4(x, y, w, h, C_BG);
    if (t >= 1000)
        number(x + w / 2 - 24, y + h / 2 - 17, t - 1000, P_MID0, 24, on ? GOLD : GREY);
    else
        centre(x + w / 2, y + h / 2, t, on ? GOLD : GREY);
}
static void button(s32 x, s32 y, s32 w, s32 h, u32 t, u32 gold)             /* gold: 0 grey, 1 golden, 2 grey with pale text */
{
    area(x, y, w, h, gold == 1 ? C_AMBER : C_PANEL);
    round4(x, y, w, h, C_BG);
    centre(x + w / 2, y + h / 2, t, gold == 1 ? ON_GOLD : gold ? GREY : WHITE);
}

/* film box, flat: band, stripe, main colour, name upright */
static const struct { u8 band, stripe, main; tone ink; } films[4] = {
    {C_RED, C_WHITE, C_PANEL, {C_WHITE1, C_WHITE2, C_WHITE}},
    {C_YELLOW, C_WHITE, C_PURPLE, {C_PURPLE_W1, C_PURPLE_W2, C_WHITE}},
    {C_YELLOW, C_RED, C_BLUE, {C_BLUE_W1, C_BLUE_W2, C_WHITE}},
    {C_ORANGE, C_RED, C_YELLOW, {C_YELLOW_B1, C_YELLOW_B2, C_BLUE}}};
static void box(u32 film, s32 x, s32 y, s32 w, s32 h, u32 name)             /* name = P_SIDE0, P_SIDEL0, P_SIDEM0 */
{
    s32 a = w * 27 / 100, b = w * 34 / 100, l = w * 10 / 100, c = x + (a - l) / 2;
    area(x, y, a, h, films[film].band);
    area(x + a, y, b - a, h, films[film].stripe);
    area(x + b, y, w - b, h, films[film].main);
    area(c, y + h * 39 / 100, l, h * 27 / 100, films[film].main);
    area(c, y + h * 72 / 100, l, h * 19 / 100, films[film].stripe);
    name += film;
    pic(name, x + (b + w) / 2 - pics[name].w / 2, y + h / 2 - pics[name].h / 2, films[film].ink);
    round4(x, y, w, h, C_BG);
}
static void battery(s32 x, s32 y)
{
    u32 n = BATTERY > 100 ? 100 : BATTERY;
    frame(x, y, 40, 20, 2, C_GREY); area(x + 40, y + 6, 3, 8, C_GREY);
    if (n)
        area(x + 4, y + 4, (s32)(2 + 30 * n / 100), 12, n <= 25 ? C_RED : C_GREY);
}
/* own colours: again whenever the official program has loaded its palette anew.  F3 stays the official placeholder red. */
static u32 colours_gone(void) { return PALETTE(0, own_colours[0].value) == PALETTE(0, 0xF3); }
static void colours(void)
{
    static const u8 planes[4] = {5, 4, 1, 2};
    u32 i, k;
    if (!colours_gone())
        return;
    for (i = 0; i < sizeof own_colours / sizeof own_colours[0]; i++)
        for (k = 0; k < 4; k++)
            colour_set(planes[k], own_colours[i].value, own_colours[i].r, own_colours[i].g, own_colours[i].b, 255);
    colour_load(0x36, 3);
}
static void ground(void)
{
    u32 i;
    colours();
    osd_begin();
    for (i = 2; i <= 4; i++)
        plane_fill(i, C_CLEAR - 0x14);
    plane = 1;
    plane_fill(plane, C_BG - 0x14);
    at = (u8 *)(VIEW + 4 * plane_word(plane));
}

/* ------------------------------------------------------------------------------------------ touch */
struct zone { s16 x0, y0, x1, y1; u16 code, unused; };
enum { Z_FILM = 1, Z_SIZE = 8, Z_DATE = 12, Z_FINDER, Z_UPRIGHT, Z_START, Z_CLOSE, Z_LAST, Z_TAB = 20, Z_LINE = 24, Z_LEFT = 28, Z_RIGHT, Z_TWO, Z_SHEET, Z_DONE, Z_NEW, Z_GOON, Z_CANCEL, Z_GRAIN = 40, Z_LEAK = 44, Z_HALO = 48, Z_OLD, Z_CORNERS, Z_STOP, Z_DUMP = 60, Z_DUMP_STOP, Z_MTA = 64, Z_MTA_STOP, Z_USB, Z_HDMI, Z_MTA_DEV = 68 };
#define TABS {24, 0, 119, 60, Z_TAB, 0}, {119, 0, 219, 60, Z_TAB + 1, 0}, {219, 0, 325, 60, Z_TAB + 2, 0}, {325, 0, 460, 60, Z_TAB + 3, 0}, {620, 0, 720, 60, Z_CLOSE, 0}
static const struct zone film_zones[] = {TABS, {470, 0, 620, 60, Z_LAST, 0},
    {24, 62, 200, 258, Z_FILM, 0}, {200, 62, 360, 258, Z_FILM + 1, 0}, {360, 62, 520, 258, Z_FILM + 2, 0}, {520, 62, 696, 258, Z_FILM + 3, 0},
    {40, 262, 142, 354, Z_SIZE, 0}, {142, 262, 240, 354, Z_SIZE + 1, 0}, {240, 262, 342, 354, Z_SIZE + 2, 0},
    {342, 262, 456, 354, Z_DATE, 0}, {456, 262, 566, 354, Z_FINDER, 0}, {566, 262, 696, 354, Z_UPRIGHT, 0}, {40, 356, 680, 480, Z_START, 0}, {0, 0, 0, 0, 0, 0}};
static const struct zone two_zones[] = {TABS,
    {416, 152, 523, 220, Z_LINE, 0}, {523, 152, 599, 220, Z_LINE + 1, 0}, {599, 152, 696, 220, Z_LINE + 2, 0},
    {416, 226, 548, 296, Z_LEFT, 0}, {548, 226, 696, 296, Z_RIGHT, 0}, {40, 340, 680, 480, Z_TWO, 0}, {0, 0, 0, 0, 0, 0}};
static const struct zone fx_zones[] = {TABS,
    {172, 72, 340, 152, Z_GRAIN, 0}, {340, 72, 508, 152, Z_GRAIN + 1, 0}, {508, 72, 696, 152, Z_GRAIN + 2, 0},
    {172, 152, 340, 234, Z_LEAK, 0}, {340, 152, 508, 234, Z_LEAK + 1, 0}, {508, 152, 696, 234, Z_LEAK + 2, 0},
    {24, 238, 254, 322, Z_HALO, 0}, {254, 238, 466, 322, Z_OLD, 0}, {466, 238, 696, 322, Z_CORNERS, 0}, {40, 356, 680, 480, Z_CLOSE, 0}, {0, 0, 0, 0, 0, 0}};
#ifdef HAVE_MTA
static const struct zone set_zones[] = {
    TABS,
    {40, 72, 356, 138, Z_USB, 0},
    {364, 72, 680, 138, Z_HDMI, 0},
    {40, 144, 680, 210, Z_MTA, 0},
    {40, 218, 680, 272, Z_MTA_DEV + 0, 0},
    {40, 278, 680, 332, Z_MTA_DEV + 1, 0},
    {40, 338, 680, 392, Z_MTA_DEV + 2, 0},
    {40, 400, 680, 470, Z_DUMP, 0},
    {0, 0, 0, 0, 0, 0}
};
static const struct zone mta_busy_zones[] = {{40, 144, 680, 210, Z_MTA_STOP, 0}, {0, 0, 0, 0, 0, 0}};
#else
static const struct zone set_zones[] = {TABS, {40, 356, 680, 480, Z_DUMP, 0}, {0, 0, 0, 0, 0, 0}};
#endif
static const struct zone dump_busy_zones[] = {{40, 356, 680, 480, Z_DUMP_STOP, 0}, {0, 0, 0, 0, 0, 0}};
static const struct zone *const tab_zones[4] = {film_zones, two_zones, fx_zones, set_zones};
static const struct zone done_zones[] = {{256, 200, 700, 298, Z_SHEET, 0}, {256, 302, 472, 440, Z_NEW, 0}, {472, 302, 700, 440, Z_DONE, 0}, {0, 0, 0, 0, 0, 0}};
static const struct zone busy_zones[] = {{256, 302, 700, 440, Z_STOP, 0}, {0, 0, 0, 0, 0, 0}};               /* while the contact sheet is made */
static const struct zone ask_zones[] = {{84, 236, 360, 364, Z_GOON, 0}, {360, 236, 636, 364, Z_CANCEL, 0}, {0, 0, 0, 0, 0, 0}};
static u32 hit(const struct zone *z, u32 xy)
{
    s32 x = (s16)xy, y = (s32)xy >> 16;
    for (; z->code; z++)
        if (x >= z->x0 && x < z->x1 && y >= z->y0 && y < z->y1)
            return z->code;
    return 0;
}
static u32 seen(u32 id)
{
    u32 i, n = TOUCHES;
    for (i = 0; i < n && i < 32; i++)
        if (TOUCH_ID(i) == id)
            return 1;
    return 0;
}
/* A message for one of our pages: how far has the finger gone?  (Behind a slow drag the official place of the release is wrong, notes/pb_touch.md.) */
static void follow(const u32 *msg)
{
    u32 xy, from = TOUCH_XY(0);
    s32 x, y;
    if (msg[2] == 0x400D0)
        moved = 0;
    if (msg[2] != 0x400D3 || !TOUCHES)
        return;
    xy = ((const u32 *)((const u32 *)msg[3])[1])[1];
    x = (s16)xy - (s16)from, y = ((s32)xy >> 16) - ((s32)from >> 16);
    if (x * x + y * y > 40 * 40)
        moved = 1;
}

/* the tap that the history holds when the finger is lifted: pressed and lifted in the same zone, not a swipe over it */
static u32 tap(const struct zone *z)
{
    u32 n = TOUCHES, a, i;
    s32 dx, dy;
    if (!n || n > 32 || TOUCH_ID(0) != 0x400D0 || moved || seen(0x400D6) || seen(0x400D7) || seen(0x400D8) || seen(0x400D9))     /* the end of a double tap is no tap either */
        return 0;
    for (i = 1; i < n; i++) {                            /* a slow or a short swipe sends no 400D3: then only the places of hold and release tell */
        dx = (s16)TOUCH_XY(i) - (s16)TOUCH_XY(0), dy = ((s32)TOUCH_XY(i) >> 16) - ((s32)TOUCH_XY(0) >> 16);
        if (dx * dx + dy * dy > 40 * 40)
            return 0;
    }
    a = hit(z, TOUCH_XY(0));
    return a && a == hit(z, TOUCH_XY(n - 1)) ? a : 0;
}
/* The second tap of a double tap, on a screen that the first one has opened or changed. */
static u32 too_soon(void) { return now_ms() - tapped < 500; }

/* ------------------------------------------------------------------------------------------ page 4000: film roll | 2 in 1 | effects */
static const u8 sizes[4] = {36, 54, 72, 36};
static const u16 reasons[] = {T_START, T_NOCARD, T_NOMODE, T_NOJPG, T_NODRIVE, T_NOWIFI, T_NO43, T_NOROOM, T_NOREST, T_NOLARGE, T_NOHDR, T_NOLAPSE, T_NOBRACKET, T_NOMEMORY};

static void film_page(u32 s)
{
    u32 i, why = roll_refused();
    if (roll_known())
        centre(545, 30, T_LASTROLL, GREY);
    for (i = 0; i < 4; i++) {
        s32 m = 120 + 160 * (s32)i;
        u32 on = (s & 3) == i;
        box(i, m - 52, 74, 104, 136, P_SIDE0);
        if (on) {
            frame(m - 60, 66, 120, 152, 3, C_AMBER);
            round4(m - 60, 66, 120, 152, C_BG);
        }
        centre(m, 238, T_FILM_0 + i, on ? WHITE : GREY);
    }
    for (i = 0; i < 3; i++)
        cell(48 + 98 * (s32)i, 272, 90, 72, 1000u + sizes[i], (s >> 2 & 3) == i);
    cell(350, 272, 102, 72, T_DATE, s & S_DATE);
    cell(460, 272, 102, 72, T_FINDER, s & S_FINDER);
    cell(570, 272, 102, 72, T_UPRIGHT, s & S_UPRIGHT);
    button(48, 364, 624, 80, reasons[why], why ? 2 : 1);
}

#if HAVE_TWO
static void two_page(u32 s)
{
    u32 i, line = s >> S_LINE & 3, right = !!(s & S_RIGHT), why = roll_refused();
    s32 k;
    for (i = 0; i < 2; i++) {                            /* what comes out: 1 and 2 are the order of the photos */
        area(48 + 144 * (s32)i, 84, 144, 192, i ? C_BLUE : C_AMBER);
        k = (s32)(i ^ right);
        pic(P_MID1 + (u32)k, 48 + 144 * (s32)i + 72 - pics[P_MID0].w / 2, 163, i ? ON_BLUE : ON_GOLD);
    }
    if (line)
        area(189, 84, 6, 192, line == 1 ? C_WHITE : C_BLACK);
    round4(48, 84, 288, 192, C_BG);
    text(348, 92, T_TWO_1, WHITE);
    text(348, 126, T_TWO_2, GREY);
    text(348, 188, T_LINE, GREY);
    for (i = 0; i < 3; i++)
        cell(450 + 76 * (s32)i, 160, 70, 56, T_NONE + i, line == i);
    text(348, 260, T_ORDER, GREY);
    cell(424, 232, 120, 56, T_LEFT, !right);
    cell(552, 232, 120, 56, T_RIGHT, right);
    if (why == NO_JPG || why == NO_DRIVE || why == NO_MODE || why == NO_HDR || why >= NO_LAPSE)
        centre(360, 324, reasons[why], GOLD);
    else if (TOO_LARGE)
        centre(360, 324, T_NOLARGE, GOLD);
    else if (why != NO_CARD && !two_fits())
        centre(360, 324, T_NOFIT, GOLD);
    button(48, 364, 624, 80, s & S_TWO ? T_TWO_OFF : T_TWO_ON, s & S_TWO ? 0 : 1);
}
_Static_assert(T_WHITE == T_NONE + 1 && T_BLACK == T_NONE + 2 && P_MID1 == P_MID0 + 1 && T_FILM_3 == T_FILM_0 + 3, "in a row");

#endif
static void fx_page(u32 s)
{
    static const u16 grain[3] = {T_NONE, T_WEAK, T_STRONG}, leak[3] = {T_NONE, T_SOME, T_EVERY};
    u32 i, why = fx_refused();
    text(48, 112, T_GRAIN, GREY);
    text(48, 192, T_LEAK, GREY);
    for (i = 0; i < 3; i++) {
        cell(176 + 168 * (s32)i, 76, 160, 72, grain[i], (s >> S_GRAIN & 3) == i);
        cell(176 + 168 * (s32)i, 156, 160, 72, leak[i], (s >> S_LEAK & 3) == i);
    }
    cell(48, 244, 202, 72, T_HALO, s & S_HALO);
    cell(258, 244, 204, 72, T_OLD, s & S_OLD);
    cell(470, 244, 202, 72, T_CORNERS, s & S_CORNERS);
    centre(360, 341, why ? reasons[why] : T_FX_NOTE, why ? GOLD : GREY);
    button(48, 364, 624, 80, T_OK, 1);
}
_Static_assert(T_TAB_SET == T_TAB_ROLL + 3, "tabs in a row");

static u32 dump_sig(void)
{
    u32 v = (dump.state & 7u) | ((dump.done & 31u) << 3) | ((dump_refused() & 15u) << 8) | ((dump.ok & 31u) << 12) | ((dump.sec_done >> 8) << 17);
#ifdef HAVE_MTA
    v ^= ((mta_st.state & 7u) << 24) ^ ((mta_st.mta_count & 15u) << 27) ^ ((dev_usb_mode & 3u) << 22) ^ ((dev_hdmi_live & 1u) << 31);
#endif
    return v;
}
static void draw_ratio(s32 y, u32 a, u32 b)
{
    s32 aw = (a > 9 ? 24 : 0) + pics[P_MID0].w;
    s32 bw = (b > 9 ? 24 : 0) + pics[P_MID0].w;
    s32 sw = pics[P_SLASH].w;
    s32 x = 360 - (aw + 8 + sw + 8 + bw) / 2;
    x = number(x, y, a, P_MID0, 24, GOLD) + 8;
    pic(P_SLASH, x, y, GREY);
    number(x + sw + 8, y, b, P_MID0, 24, GREY);
}
static void set_page(void)
{
    static const u16 dump_why[] = {0, T_NOCARD, T_NOMODE, T_NOWIFI, T_NOBAT, T_NOREST, T_NOROOM};
    u32 st = dump.state, tot = dump.total ? dump.total : 16u, why;
    centre(360, 120, T_DUMP_1, WHITE);
    if (st == DUMP_BUSY) {
        u32 td = dump.sec_total >> 6, dd = dump.sec_done >> 6;
        s32 bw = (s32)div32(520u * (dd > td ? td : dd), td ? td : 1u);
        centre(360, 185, T_DUMPING, GOLD);
        draw_ratio(222, dump.done, tot);
        area(100, 276, 520, 10, C_PANEL);
        if (bw > 0)
            area(100, 276, bw, 10, C_AMBER);
        button(48, 364, 624, 80, T_STOP, 0);
        return;
    }
    if (st == DUMP_DONE) {
        centre(360, 210, T_DUMPOK, GOLD);
        area(100, 276, 520, 10, C_AMBER);
        button(48, 364, 624, 80, T_OK, 1);
        return;
    }
    why = dump_refused();
    if (st == DUMP_FAIL || st == DUMP_STOPPED) {
        centre(360, 200, st == DUMP_STOPPED ? T_DUMPSTOP : T_DUMPERR, GOLD);
        draw_ratio(236, dump.ok, tot);
    }
    if (why)
        centre(360, 324, dump_why[why], GOLD);
#ifdef HAVE_MTA
    {
        /* Compact 5x7 ASCII font (0x20..0x7E) in .rodata for discovered BLE device names */
        static const u8 font5x7[95][5] = {
            {0x00,0x00,0x00,0x00,0x00},{0x00,0x00,0x5F,0x00,0x00},{0x00,0x07,0x00,0x07,0x00},{0x14,0x7F,0x14,0x7F,0x14},{0x24,0x2A,0x7F,0x2A,0x12},
            {0x23,0x13,0x08,0x64,0x62},{0x36,0x49,0x55,0x22,0x50},{0x00,0x05,0x03,0x00,0x00},{0x00,0x1C,0x22,0x41,0x00},{0x00,0x41,0x22,0x1C,0x00},
            {0x14,0x08,0x3E,0x08,0x14},{0x08,0x08,0x3E,0x08,0x08},{0x00,0x50,0x30,0x00,0x00},{0x08,0x08,0x08,0x08,0x08},{0x00,0x60,0x60,0x00,0x00},
            {0x20,0x10,0x08,0x04,0x02},{0x3E,0x51,0x49,0x45,0x3E},{0x00,0x42,0x7F,0x40,0x00},{0x42,0x61,0x51,0x49,0x46},{0x21,0x41,0x45,0x4B,0x31},
            {0x18,0x14,0x12,0x7F,0x10},{0x27,0x45,0x45,0x45,0x39},{0x3C,0x4A,0x49,0x49,0x30},{0x01,0x71,0x09,0x05,0x03},{0x36,0x49,0x49,0x49,0x36},
            {0x06,0x49,0x49,0x29,0x1E},{0x00,0x36,0x36,0x00,0x00},{0x00,0x56,0x36,0x00,0x00},{0x08,0x14,0x22,0x41,0x00},{0x14,0x14,0x14,0x14,0x14},
            {0x00,0x41,0x22,0x14,0x08},{0x02,0x01,0x51,0x09,0x06},{0x32,0x49,0x79,0x41,0x3E},{0x7E,0x11,0x11,0x11,0x7E},{0x7F,0x49,0x49,0x49,0x36},
            {0x3E,0x41,0x41,0x41,0x22},{0x7F,0x41,0x41,0x22,0x1C},{0x7F,0x49,0x49,0x49,0x41},{0x7F,0x09,0x09,0x09,0x01},{0x3E,0x41,0x49,0x49,0x7A},
            {0x7F,0x08,0x08,0x08,0x7F},{0x00,0x41,0x7F,0x41,0x00},{0x20,0x40,0x41,0x3F,0x01},{0x7F,0x08,0x14,0x22,0x41},{0x7F,0x40,0x40,0x40,0x40},
            {0x7F,0x02,0x0C,0x02,0x7F},{0x7F,0x04,0x08,0x10,0x7F},{0x3E,0x41,0x41,0x41,0x3E},{0x7F,0x09,0x09,0x09,0x06},{0x3E,0x41,0x51,0x21,0x5E},
            {0x7F,0x09,0x19,0x29,0x46},{0x46,0x49,0x49,0x49,0x31},{0x01,0x01,0x7F,0x01,0x01},{0x3F,0x40,0x40,0x40,0x3F},{0x1F,0x20,0x40,0x20,0x1F},
            {0x3F,0x40,0x38,0x40,0x3F},{0x63,0x14,0x08,0x14,0x63},{0x07,0x08,0x70,0x08,0x07},{0x61,0x51,0x49,0x45,0x43},{0x00,0x7F,0x41,0x41,0x00},
            {0x02,0x04,0x08,0x10,0x20},{0x00,0x41,0x41,0x7F,0x00},{0x04,0x02,0x01,0x02,0x04},{0x40,0x40,0x40,0x40,0x40},{0x00,0x01,0x02,0x04,0x00},
            {0x20,0x54,0x54,0x54,0x78},{0x7F,0x48,0x44,0x44,0x38},{0x38,0x44,0x44,0x44,0x20},{0x38,0x44,0x44,0x48,0x7F},{0x38,0x54,0x54,0x54,0x18},
            {0x08,0x7E,0x09,0x01,0x02},{0x0C,0x52,0x52,0x52,0x3E},{0x7F,0x08,0x04,0x04,0x78},{0x00,0x44,0x7D,0x40,0x00},{0x20,0x40,0x44,0x3D,0x00},
            {0x7F,0x10,0x28,0x44,0x00},{0x00,0x41,0x7F,0x40,0x00},{0x7C,0x04,0x18,0x04,0x78},{0x7C,0x08,0x04,0x04,0x78},{0x38,0x44,0x44,0x44,0x38},
            {0x7C,0x14,0x14,0x14,0x08},{0x08,0x14,0x14,0x18,0x7C},{0x7C,0x08,0x04,0x04,0x08},{0x48,0x54,0x54,0x54,0x20},{0x04,0x3F,0x44,0x40,0x20},
            {0x3C,0x40,0x40,0x20,0x7C},{0x1C,0x20,0x40,0x20,0x1C},{0x3C,0x40,0x30,0x40,0x3C},{0x44,0x28,0x10,0x28,0x44},{0x0C,0x50,0x50,0x50,0x3C},
            {0x44,0x64,0x54,0x4C,0x44},{0x00,0x08,0x36,0x41,0x00},{0x00,0x00,0x7F,0x00,0x00},{0x00,0x41,0x36,0x08,0x00},{0x08,0x04,0x08,0x10,0x08},
        };
        static const u16 usb_txt[3] = {T_USB_MSC, T_USB_UVC, T_USB_DBG};
        u32 ms = mta_st.state;
        u32 um = dev_usb_mode % 3u;
        button(48, 76, 304, 58, usb_txt[um], um ? 1 : 0);
        button(368, 76, 304, 58, dev_hdmi_live ? T_HDMI_ON : T_HDMI_OFF, dev_hdmi_live ? 1 : 0);
        button(48, 148, 624, 58, (ms >= 1 && ms <= 4) ? T_STOP : T_MTA_BTN, (ms >= 1 && ms <= 4) ? 0 : 1);
        for (u32 i = 0; i < 3; i++) {
            s32 y = 220 + (s32)(i * 60);
            char lbl[36];
            if (mta_get_dev_label(i, lbl, (int)sizeof(lbl))) {
                area(48, y, 624, 52, C_PANEL);
                area(48, y, 6, 52, C_AMBER);
                /* Mini phone icon */
                area(70, y + 11, 20, 30, C_WHITE);
                area(73, y + 14, 14, 21, C_PANEL);
                area(78, y + 37, 4, 2, C_PANEL);
                /* Draw ASCII label (2x scale) */
                s32 cx = 104, cy = y + 19;
                for (const char *s = lbl; *s && cx + 10 < 660; s++, cx += 12) {
                    u8 ch = (u8)*s;
                    if (ch < 0x20 || ch > 0x7E) ch = '?';
                    const u8 *g = font5x7[ch - 0x20];
                    for (int col = 0; col < 5; col++) {
                        u8 bits = g[col];
                        for (int row = 0; row < 7; row++) {
                            if (bits & (1u << row)) {
                                area(cx + col * 2, cy + row * 2, 2, 2, C_WHITE);
                            }
                        }
                    }
                }
            }
        }
        if (ms == 1 || ms == 2)
            centre(360, 310, T_MTA_SCAN, GOLD);
        else if (ms == 3)
            centre(360, 310, T_MTA_WIFI, GOLD);
        else if (ms == 4)
            centre(360, 310, T_MTA_SEND, GOLD);
        else if (ms == 5 && mta_st.mta_count == 0)
            centre(360, 310, T_MTA_OK, GOLD);
        else if (ms == 6)
            centre(360, 310, T_MTA_ERR, GOLD);
        button(48, 404, 624, 60, T_DUMP_BTN, why ? 2 : 1);
        return;
    }
#endif
    button(48, 364, 624, 80, T_DUMP_BTN, why ? 2 : 1);
}

static u32 refusal(void) { return 1 + roll_refused() + (TOO_LARGE ? 256 : 0) + (HAVE_TWO && two_fits() ? 512 : 0) + (fx_refused() << 12); }
static u32 page_id(void) { return PAGE_NOW ? MEM32(PAGE_NOW) : ~0u; }
/* A drawing function may be served late, when the page has already changed: it does nothing then. */
static void choose_draw(u32 arg)
{
    u32 s = setup(), t = tab, i;
    s32 x = 48, w;
    (void)arg;
    if (page_id() != PAGE_ROLL)
        return;
    ground();
    for (i = 0; i < 4; i++, x += w + 40) {
        w = width(T_TAB_ROLL + i);
        text(x, 30, T_TAB_ROLL + i, t == i ? WHITE : GREY);
        if (t == i)
            area(x, 50, w, 4, C_AMBER);
    }
    pic(P_CLOSE_X, 646, 17, GREY);
    drawn_why = refusal();
    drawn_dump = dump_sig();
    if (t == 3)
        set_page();
    else if (t == 2)
        fx_page(s);
#if HAVE_TWO
    else if (t)
        two_page(s);
#endif
    else
        film_page(s);
    osd_end();
}

/* ------------------------------------------------------------------------------------------ the photo screen during a roll */
/* The finder: the hole in our plane.  Upright photos: 270 x 360 at (48, 60); others: 330 x 248 at (48, 72), the picture in the middle of it. */
static const struct { s16 x, y, w, h; } holes[2] = {{48, 72, 330, 248}, {48, 60, 270, 360}};
static void strip(s32 x, s32 y, s32 w, u32 n, u32 done, u32 next)           /* a mark for every photo */
{
    u32 i;
    s32 step = n == 36 ? w / 36 : n == 54 ? w / 54 : w / 72;
    for (i = 0; i < n; i++)
        area(x + (s32)i * step, y, step - 2, 14, i < done ? C_AMBER : i == done && next ? C_WHITE : C_LINE);
}
#define LEFT MEM32(0xC1514838)                           /* the self-timer: seconds left.  A count that was broken off can leave its last number there, so it only holds while it goes on */
static u32 seconds(void) { u32 n = LEFT; return n < 32 && now_ms() - counted < 2500 ? n : 0; }
static u32 more(void)                                    /* what the screen shows beside the roll's own word */
{
    u32 why = roll_trouble();
    if (!why && photos_rest())
        why = card_state() != 1 ? NO_CARD : !PICTURES_LEFT && roll_state() != FULL ? NO_ROOM : 0;
    return asking | crop_on() << 1 | why << 2 | (BATTERY & 255) << 8 | seconds() << 16 | fx_shown() << 31;
}
static void signs(s32 x, s32 middle, u32 fx)             /* what else happens to the photos */
{
    if (ROLL & R_DATE)
        x = text(x, middle, T_DATE, DIM) + 18;
    if (fx)
        text(x, middle, T_TAB_LOOK, DIM);
}
static void shoot_draw(u32 arg)
{
    s32 x, y;
    u32 m = more(), up = m >> 1 & 1, why = m >> 2 & 63, finder = ROLL & R_FINDER, n = roll_taken(), size = roll_size(), hint;
    if (!roll_on() || PAGE_NOW != PHOTO_PAGE)
        return;
    if (!PLAIN) {                                        /* a message that covers the screen, "the lens is locked" */
        boxed = 1;
        photo_draw(arg);
        return;
    }
    drawn_roll = ROLL;
    drawn_more = m;
    ground();
    if (m & 1) {
        centre(360, 140, T_ASK, WHITE);
        centre(360, 190, T_KEPT, GREY);
        button(96, 256, 256, 88, T_GOON, 1);
        button(368, 256, 256, 88, T_CANCEL, 0);
        osd_end();
        return;
    }
    battery(629, 20);
    hint = roll_state() == FULL ? T_DONE : why == NO_MODE ? T_DIAL : why ? reasons[why] : roll_state() == EXPOSED ? T_WIND : T_CANCELHINT;
    if (finder) {
        area(holes[up].x, holes[up].y, holes[up].w, holes[up].h, C_CLEAR);  /* the live picture is seen here */
        frame(holes[up].x - 3, holes[up].y - 3, holes[up].w + 6, holes[up].h + 6, 3, C_LINE);
        x = up ? 342 : 402, y = up ? 76 : 69;
        box(roll_film(), x, up ? 244 : 226, 72, 94, P_SIDEM0);
        text(x + 88, up ? 272 : 254, T_FILM_0 + roll_film(), GREY);
        signs(x + 88, up ? 308 : 290, m >> 31);
        if (up)
            strip(342, 362, 330, size, n, roll_state() == READY);
        else
            strip(48, 348, 624, size, n, roll_state() == READY);
    } else {
        box(roll_film(), 48, 72, 144, 188, P_SIDEL0);
        centre(120, 288, T_FILM_0 + roll_film(), GREY);
        signs(48, 30, m >> 31);
        x = 296, y = 100;
        strip(48, 340, 624, size, n, roll_state() == READY);
    }
    x = number(x, y, n, P_BIG0, 90, WHITE) + 8;
    pic(P_SLASH, x, y + 98, GREY);                       /* "/ 36" beside the big number, on its base line */
    number(x + 24, y + 98, size, P_MID0, 24, GREY);
    x = finder && up ? 342 : 48;
    if (m >> 16 & 31) {                                  /* the self-timer runs */
        number(x, finder && up ? 392 : 396, m >> 16 & 31, P_MID0, 24, GOLD);
        osd_end();
        return;
    }
    text(x + width(hint) > 700 ? 700 - width(hint) : x, finder && up ? 408 : 412, hint, hint == T_CANCELHINT ? DIM : GOLD);
    osd_end();
}

/* ------------------------------------------------------------------------------------------ page 4001: the roll is finished, or the last one */
#if HAVE_TWO
#define SHEET sheet.state
#define SHEET_DONE sheet.done
#define SHEET_N (sheet.n ? sheet.n : 1)
#define SHEET_BAD sheet.bad
#else
#define SHEET 0u
#define SHEET_BAD 0u
#define SHEET_DONE 0u
#define SHEET_N 1u
#endif
static void done_draw(u32 arg)
{
    s32 x;
    u32 s = SHEET, n = SHEET_N;
    (void)arg;
    if (page_id() != PAGE_DONE)
        return;
    drawn_sheet = s << 8 | SHEET_DONE;
    ground();
    box(roll_film(), 56, 92, 168, 220, P_SIDEL0);
    centre(140, 340, T_FILM_0 + roll_film(), GREY);
    text(272, 112, finished ? T_DONE : T_LAST, WHITE);
    x = number(272, 146, roll_taken(), P_MID0, 24, GOLD);
    text(x + 12, 163, T_PHOTOS, GREY);
    if (s == 1) {
        text(272, 234, T_SHEETING, WHITE);
        area(272, 264, 400, 8, C_PANEL);
        area(272, 264, (s32)(div32(400 * SHEET_DONE, n)), 8, C_AMBER);
        button(272, 312, 400, 72, T_STOP, 0);            /* the live view comes back only behind it, so nothing else is offered */
        osd_end();
        return;
    }
    if (s == 2) {
        text(272, SHEET_BAD ? 230 : 246, T_SHEETOK, GOLD);
        if (SHEET_BAD)
            text(272, 264, T_MISSING, GREY);
    } else if (HAVE_TWO)
        button(272, 210, 400, 72, !s ? T_SHEET : card_state() == 1 && MEM32(0xC14010E4) < SHEET_KB ? T_NOROOM : SHEET_BAD >= n ? T_SHEETBAD : T_SHEETFAIL, s ? 2 : 1);
    button(272, 312, 192, 72, T_NEWROLL, 0);
    button(480, 312, 192, 72, T_OK, 0);
    osd_end();
}

#if HAVE_TWO
/* ------------------------------------------------------------------------------------------ 2 in 1, effects: signs on the normal photo screen, in its icon plane */
void chip(u32 icons, u32 what)                           /* inside begin and end; what = two_shown() | fx_shown() << 4 */
{
    u32 two = what & 15, fx = what >> 4;
    s32 w = two ? width(T_CHIP_1 - 1 + two) + 24 : 0, v = fx ? width(T_CHIP_FX) + 24 : 0, left = 360 - (w + v + (two && fx ? 8 : 0)) / 2,
        x = MEM8(0xC14011CC) == 2 ? 208 : 180;           /* the 3:4 part of the live picture; 16:9 is lower */
    plane = icons;
    at = (u8 *)(VIEW + 4 * plane_word(plane));
    fill_rect(plane, 214, 44, 292, 32, 0xE5);            /* E5 = the transparent value of the icon plane */
    fill_rect(plane, 178, 44, 32, 14, 0xE5); fill_rect(plane, 510, 44, 32, 14, 0xE5);
    fill_rect(plane, 178, 424, 32, 14, 0xE5); fill_rect(plane, 510, 424, 32, 14, 0xE5);
    if (fx) {
        area(left + (two ? w + 8 : 0), 46, v, 28, C_SHADE);
        text(left + (two ? w + 8 : 0) + 12, 60, T_CHIP_FX, WHITE);
    }
    if (!two)
        return;
    area(left, 46, w, 28, C_SHADE);
    text(left + 12, 60, T_CHIP_1 - 1 + two, two == 4 ? GREY : WHITE);
    if (two == 4)
        return;
    area(x, 46, 2, 10, C_WHITE); area(718 - x, 46, 2, 10, C_WHITE);
    area(x, 426, 2, 10, C_WHITE); area(718 - x, 426, 2, 10, C_WHITE);
}
_Static_assert(T_CHIP_2 == T_CHIP_1 + 1 && T_CHIP_W == T_CHIP_1 + 2 && T_CHIP_N == T_CHIP_1 + 3 && T_TAB_TWO == T_TAB_ROLL + 1 && T_TAB_LOOK == T_TAB_ROLL + 2, "in a row");

#endif
/* ------------------------------------------------------------------------------------------ behaviour, only in the user interface task */
static void show(void (*f)(u32))
{
    u32 q[3];
    q[0] = (u32)f; q[1] = 0xF; q[2] = 0;
    osd_request(q);
}

/* Hook 37788: a packet for the picture plane; +68, +6A size and +6C, +6E place of the part that is shown, +7A, +7C size and +7E, +80 place on the
 * screen, byte +83 plane.  Pixels of the live picture are 8:9, its lines are the scene's height: so 3:4 of the scene = 27/32 of the lines. */
static u32 own_page(void) { return page_id() == PAGE_ROLL || page_id() == PAGE_DONE; }
static u32 shape(void) { return !roll_on() || !(ROLL & R_FINDER) || (page_id() && !own_page()) ? 0 : 1 + crop_on(); }
u32 finder(u8 *p)
{
    u32 s = shape(), w, h, v;
    if (!s || p[0x83] || MEM8(0xC150B2D8) != 5)
        return 0;
    if (s == 2) {
        w = MEM16(p + 0x68), v = MEM16(p + 0x6A) * 27u / 32 & ~1u;
        if (v < w)
            MEM16(p + 0x6C) = (u16)(MEM16(p + 0x6C) + ((w - v) / 2 & ~1u)), MEM16(p + 0x68) = (u16)v;
        w = 270, h = 360;
    } else {
        w = MEM16(p + 0x7A), h = MEM16(p + 0x7C);        /* as the camera shows it on the whole screen, smaller */
        if (!w || !h)
            return 0;
        if (w * 248 >= h * 330)
            h = div32(h * 330, w) & ~1u, w = 330;
        else
            w = div32(w * 248, h) & ~1u, h = 248;
    }
    MEM16(p + 0x7A) = (u16)w, MEM16(p + 0x7C) = (u16)h;
    MEM16(p + 0x7E) = (u16)(holes[s - 1].x + ((u32)(holes[s - 1].w) - w) / 2);
    MEM16(p + 0x80) = (u16)(holes[s - 1].y + ((u32)(holes[s - 1].h) - h) / 2);
    return 1;
}
static void finder_now(void)                             /* at a change: the last official packet of the picture plane once more */
{
    u32 b[0xA0 / 4], i;
    if (MEM8(0xC150B2D8) != 5)
        return;
    window = shape();
    for (i = 0; i < 0xA0 / 4; i++)
        b[i] = MEM32(0xC150B39C + 4 * i);
    finder((u8 *)b);
    picture_packet(b);
}
s32 review(void *packet) { return roll_on() ? 0 : picture_packet(packet); }                  /* hook 11FEB0 */
/* Hooks 5A4B8, 5A530: the photo page's own drawing does not come during a roll, except a message that covers the screen, and not over our pages: the
 * tick runs in the camera's main task, which may open a page while the interface task is still busy with the photo page.
 * 12C8D8, the full picture after a turn of the mode dial, does more than drawing: it takes back the mark C14255B8, which keeps the shutter key locked
 * since the turn, and hands the new mode to the camera side.  So it runs, and our picture comes over it at once. */
extern void mode_drawn(void);                            /* 12C8D8 */
/* One second of the self-timer: draws the number, but also counts and sets the alarm for the next second.  So it runs as well, our picture comes over
 * it at once. */
#define COUNT_DOWN 0x12D890u
#define COUNT_SHOW 0x12D834u                             /* the first number */
u32 may_draw(u32 f)
{
    if (f < 0x127000 || f >= 0x136000)
        return 1;
    if (own_page())                                      /* the photo page takes the mark back too when it is opened */
        return 0;
    if (!roll_on() || PAGE_NOW != PHOTO_PAGE)
        return 1;
    if (!PLAIN) {
        boxed = 1;
        return 1;
    }
    if (f == COUNT_DOWN || f == COUNT_SHOW)
        counted = now_ms();
    if (f == (u32)mode_drawn || f == COUNT_DOWN)
        ((void (*)(void))f)();
    if (f == (u32)mode_drawn || f == COUNT_DOWN || f == COUNT_SHOW)
        shoot_draw(0);
    if (f == COUNT_DOWN || f == COUNT_SHOW)
        boxed = 1;                                       /* asked for one plane only: the tick paints the others */
    return 0;
}

extern void official_msg(u32 page, const u32 *msg);      /* 132D9C without our hook */
/* what the photo page has in the flash: three draw functions */
static const struct { u16 at; u32 own; } draws[3] = {{0x41C, 0x12A3EC}, {0x420, 0x12CB4C}, {0x424, 0x12AAB8}};
static void take_over(u32 on)
{
    u32 k, v;
    for (k = 0; k < 3; k++) {
        v = !on ? draws[k].own : k < 2 ? (u32)shoot_draw : 0;
        if (MEM32(PHOTO_PAGE + draws[k].at) != v)
            MEM32(PHOTO_PAGE + draws[k].at) = v;
    }
}

/* A turn of the mode dial that came while the photo page could not have it: the official page changes the way of taking photos, or goes to the movie page. */
static void dial_again(void)
{
    u32 d[2], q[2], m[4];
    dialled = 0;
    d[0] = slot_now(), d[1] = 0;
    q[0] = 0x200C0, q[1] = (u32)d;
    m[0] = m[1] = 0, m[2] = 0x200C0, m[3] = (u32)q;
    official_msg(PHOTO_PAGE, m);
}
static void home(void)
{
    open_page(CTX, 0);
    if (dialled && !(roll_on() && slot_now() == 5))
        dial_again();
}

static void leave(u32 page)                              /* the roll is over */
{
    roll_end();
    asking = half = full = 0;
    take_over(0);
    finder_now();                                        /* whole picture again */
    if (page)
        open_page(CTX, page);
    else
        home();
}

static void last_roll(u32 now)                           /* page 4001; now = the roll has just been finished */
{
    finished = now;
#if HAVE_TWO
    if (sheet.state != 1)
        sheet.state = 0;                                 /* another sheet can be made whenever the page is opened */
#endif
    if (now)
        leave(PAGE_DONE);
    else
        open_page(CTX, PAGE_DONE);
}

static void choose_left(u32 page)
{
    (void)page;
    if (dump.state == DUMP_BUSY)
        dump.stop = 1;
}

static void choose_msg(u32 page, const u32 *msg)
{
    u32 z, s = setup();
    (void)page;
    if (msg[2] == 0x200C0)
        dialled = 1;
    if (dump.state == DUMP_BUSY && (msg[2] >> 8 == 0x100 || msg[2] == 0x200C0))
        dump.stop = 1;
    follow(msg);
    if (msg[2] == 0x400D0)
        finger = 1;
    if (msg[2] != 0x400D1)
        return;
    finger = 0;
    if (too_soon()) {
        touch_forget();
        return;
    }
#ifdef HAVE_MTA
    z = seen(0x400D6) ? (dump.state == DUMP_BUSY ? Z_DUMP_STOP : (mta_st.state >= 1 && mta_st.state <= 4) ? Z_MTA_STOP : Z_CLOSE)
                      : tap(tab == 3 && dump.state == DUMP_BUSY ? dump_busy_zones : (tab == 3 && mta_st.state >= 1 && mta_st.state <= 4) ? mta_busy_zones : tab_zones[tab]);
#else
    z = seen(0x400D6) ? (dump.state == DUMP_BUSY ? Z_DUMP_STOP : Z_CLOSE) : tap(tab == 3 && dump.state == DUMP_BUSY ? dump_busy_zones : tab_zones[tab]);        /* swipe up: back */
#endif
    touch_forget();
    if (z >= Z_FILM && z < Z_FILM + 4) setup_change(3, z - Z_FILM);
    else if (z >= Z_SIZE && z < Z_SIZE + 3) setup_change(0xC, (z - Z_SIZE) << 2);
    else if (z == Z_DATE) setup_change(S_DATE, ~s & S_DATE);
    else if (z == Z_FINDER) setup_change(S_FINDER, ~s & S_FINDER);
    else if (z == Z_UPRIGHT) setup_change(S_UPRIGHT, ~s & S_UPRIGHT);
    else if (z >= Z_TAB && z < Z_TAB + 4) tab = z - Z_TAB;
    else if (z >= Z_GRAIN && z < Z_GRAIN + 3) setup_change(3u << S_GRAIN, (z - Z_GRAIN) << S_GRAIN);
    else if (z >= Z_LEAK && z < Z_LEAK + 3) setup_change(3u << S_LEAK, (z - Z_LEAK) << S_LEAK);
    else if (z == Z_HALO) setup_change(S_HALO, ~s & S_HALO);
    else if (z == Z_OLD) setup_change(S_OLD, ~s & S_OLD);
    else if (z == Z_CORNERS) setup_change(S_CORNERS, ~s & S_CORNERS);
    else if (z >= Z_LINE && z < Z_LINE + 3) setup_change(3u << S_LINE, (z - Z_LINE) << S_LINE);
    else if (z == Z_LEFT) setup_change(S_RIGHT, 0);
    else if (z == Z_RIGHT) setup_change(0, S_RIGHT);
#if HAVE_TWO
    else if (z == Z_TWO) {
        tapped = now_ms();                               /* a double tap is one tap */
        setup_change(S_TWO, ~s & S_TWO);
        two_fresh();
        if (!(s & S_TWO)) {                              /* switched on: back to take photos */
            home();
            return;
        }
    }
#endif
    else if (z == Z_START) {
        if (!roll_begin()) {
            asking = half = full = 0;
            tapped = now_ms();
            take_over(1);
            home();
            finder_now();
            return;
        }
    } else if (z == Z_LAST) {
        tapped = now_ms();
        if (!tab && roll_known())
            last_roll(0);
        return;
    } else if (z == Z_DUMP_STOP) {
        dump.stop = 1;
        tapped = now_ms();
#ifdef HAVE_MTA
    } else if (z == Z_USB) {
        dev_usb_mode = (dev_usb_mode + 1u) % 3u;
        tapped = now_ms();
    } else if (z == Z_HDMI) {
        dev_hdmi_live = !dev_hdmi_live;
        tapped = now_ms();
    } else if (z == Z_MTA_STOP) {
        mta_stop();
        tapped = now_ms();
    } else if (z == Z_MTA) {
        tapped = now_ms();
        if (mta_st.state == 5 || mta_st.state == 6)
            mta_st.state = 0;
        mta_start_scan();
    } else if (z >= Z_MTA_DEV && z < Z_MTA_DEV + 3) {
        u32 idx = z - Z_MTA_DEV;
        char lbl[36];
        if (mta_get_dev_label(idx, lbl, (int)sizeof(lbl))) {
            tapped = now_ms();
            if (mta_st.state == 5 || mta_st.state == 6)
                mta_st.state = 0;
            mta_start_send_dev(0, idx);
        }
#endif
    } else if (z == Z_DUMP) {
        tapped = now_ms();
        if (dump.state == DUMP_DONE) {
            dump.state = DUMP_IDLE;
            home();
            return;
        }
        if (dump.state != DUMP_BUSY && !dump_refused())
            dump_start();
    } else if (z == Z_CLOSE) {
        tapped = now_ms();
        home();
        return;
    } else
        return;
    show(choose_draw);
}

#if HAVE_TWO
/* Left on any way.  The playback page waits for the worker task while it opens, so the contact sheet has to end now and not at the next tick. */
static void done_left(u32 page)
{
    (void)page;
    if (sheet.state == 1)
        sheet.stop = 1;
}
#endif
static void done_msg(u32 page, const u32 *msg)
{
    u32 z;
    (void)page;
    if (msg[2] == 0x200C0)
        dialled = 1;
#if HAVE_TWO
    if (sheet.state == 1 && (msg[2] >> 8 == 0x100 || msg[2] == 0x200C0))    /* a key, also the power lever */
        sheet.stop = 1;
#endif
    follow(msg);
    if (msg[2] == 0x400D0)
        finger = 1;
    if (msg[2] != 0x400D1)
        return;
    finger = 0;
    if (too_soon()) {
        touch_forget();
        return;
    }
#if HAVE_TWO
    z = tap(sheet.state == 1 ? busy_zones : done_zones);
    touch_forget();
    if (z == Z_STOP)
        sheet.stop = 1, tapped = now_ms();               /* the second tap of a double tap must not hit what comes in its place */
    if (z == Z_SHEET && sheet.state != 1 && sheet.state != 2) {
        sheet_start();
        show(done_draw);
    }
#else
    z = tap(done_zones);
    touch_forget();
#endif
    if (z == Z_DONE || z == Z_NEW) {
        tapped = now_ms();
        tab = 0;
        if (z == Z_NEW)
            open_page(CTX, PAGE_ROLL);
        else
            home();
    }
}

/* The press after the one that has begun an exposure with the time TIME ends it: the same question as in the official page, 12E580. */
static u32 ends_exposure(void) { return SHOOTING && get_prop(PROP_SPEED) == 0x4D; }

/* Message function of the photo page: keys, dials, touch, answers of the camera.  msg[2] = event, coordinates in the touch history. */
void photo_msg(u32 page, const u32 *msg)
{
    u32 id = msg[2], z;
#if HAVE_TWO
    if (sheet.state == 1 && (id >> 8 == 0x100 || id == 0x200C0)) {         /* a key: the contact sheet ends, it needs the memory that playback and movie use */
        sheet.stop = 1;
        if (id >= 0x10040 && id < 0x10060)
            return;
    }
#endif
    if (id == 0x400D0)
        finger = 0;
    if ((id - 0x400D0 < 12 && too_soon()) || (id == 0x400D1 && finger)) {    /* or a key has led here while the finger was on one of our pages */
        finger = 0;
        touch_forget();
        return;
    }
    if (id == 0x200C0)
        dialled = 0;
    else if (dialled && !(roll_on() && slot_now() == 5)) {                 /* a key has led from one of our pages to the photo page */
        dial_again();
        if (PAGE_NOW != PHOTO_PAGE)
            return;
    }
    if (!roll_on()) {
        if (id == 0x400D1 && seen(0x400D7) && PAGE_READY && !photo_shown()) {    /* swiped down */
            touch_forget();
            official_msg(page, msg);                     /* the official page gives up what it had marked at the press */
            if (dump.state != DUMP_BUSY)
                dump.state = DUMP_IDLE;
            open_page(CTX, PAGE_ROLL);
            return;
        }
        official_msg(page, msg);
        return;
    }
    if (id - 0x400D0 < 12) {                             /* touch: ours alone */
        follow(msg);
        if (id == 0x400D2 && !asking && !SHOOTING && !too_soon())       /* double tap; not during an exposure: the key that ends it has to stay with this page */
            asking = 1, tapped = now_ms(), touch_forget(), show(shoot_draw);                                  /* a third quick tap is no answer */
        if (id == 0x400D1) {
            z = asking ? tap(ask_zones) : 0;
            touch_forget();
            if (z == Z_CANCEL && !SHOOTING)
                leave(0), tapped = now_ms();
            if (z == Z_GOON)
                asking = 0, tapped = now_ms(), show(shoot_draw);
        }
        return;
    }
    switch (id) {
    case 0x10030:                                        /* half press: only with film before the shutter */
        half = 0;
        if (asking)
            asking = 0, show(shoot_draw);
        if ((roll_state() != READY || roll_trouble()) && !ends_exposure())
            return;
        half = 1;
        break;
    case 0x10031:                                        /* let go */
        if (!half)
            return;
        half = 0;
        break;
    case 0x10032:                                        /* pressed through */
        full = 0;
        if ((!half || roll_state() != READY || roll_trouble()) && !ends_exposure())
            return;
        full = 1;
        break;
    case 0x10033:
        if (!full)
            return;
        full = 0;
        break;
    case 0x200C1:                                        /* the dial winds the film on */
        if (roll_state() == EXPOSED)
            roll_wind(), show(shoot_draw);
        return;
    case 0x10040: case 0x10041: case 0x10042:            /* movie */
    case 0x10050: case 0x10051: case 0x10054: case 0x10055:                     /* playback, focus point */
        return;
    case 0x200C0: case 0x29: case 0x3D: case 0xE: case 0xF:                     /* mode dial: the official page would go to the movie page */
        if (slot_now() == 5) {
            if (id == 0x200C0)
                dialled = 1;
            return;
        }
        break;
    case 0x62:                                           /* a timer; 2C0 = the focus ring was turned: magnifier page */
        if (*(const u32 *)((const u32 *)msg[3])[1] == 0x2C0)
            return;
        break;
    }
    official_msg(page, msg);
}

/* after every message and at least every 100 ms */
void pages_tick(void)
{
    u32 t = now_ms(), on = roll_on(), s;
    if (!installed)
        return;
    roll_tick(t < last);
    dump_tick(t < last);
#ifdef HAVE_MTA
    mta_tick(t < last);
#endif
    if (t < last) {                                      /* switched on again */
        asking = half = full = since = dialled = finger = 0;
        tapped = t - 1000;
        drawn_roll = window = 0;
        shot_forget();
        fx_forget();
#if HAVE_TWO
        if (sheet.state == 1)
            sheet.state = 0;
        two_fresh();
#endif
    }
    last = t;
    take_over(on);
#if HAVE_TWO
    two_tick();
#endif
#if HAVE_TWO
    if (sheet.state == 1 && page_id() != PAGE_DONE)      /* half press, Q, playback, movie: these pages need the memory or the worker task */
        sheet.stop = 1;
#endif
    if (PAGE_NOW != PHOTO_PAGE) {
        hidden = 1;
        if (dump.state == DUMP_BUSY && (page_id() != PAGE_ROLL || tab != 3))
            dump.stop = 1;
        if (page_id() == PAGE_DONE && drawn_sheet != (SHEET << 8 | SHEET_DONE))
            show(done_draw);
        if (page_id() == PAGE_ROLL && (drawn_why != refusal() || (tab == 3 && drawn_dump != dump_sig())))
            show(choose_draw);
        if (window && !shape())                          /* the movie page: the whole picture */
            finder_now();
        return;
    }
    if (!on)
        return;
    roll_quiet();
    if (hidden || window != shape())                     /* back from another page, or the module has just come, or another aspect: the small picture */
        hidden = 0, finder_now();
    if (roll_state() == FULL) {
        s = half || full || SHOOTING;                    /* the exposure may last as long as it likes */
        if (!since || s)
            since = t | 1;
        if (!s && ((photos_rest() && !roll_owed()) || (s32)(t - since) > 30000)) {
            last_roll(1);                                /* the roll ends here: however the user leaves that page, the normal photo screen comes */
            return;
        }
    } else
        since = 0;
    if (!PLAIN) {                                        /* a message of the camera covers the screen */
        boxed = 1;
        return;
    }
    if (boxed || drawn_roll != ROLL || drawn_more != more() || colours_gone()) {
        boxed = 0;
        show(shoot_draw);
    }
}

/* ------------------------------------------------------------------------------------------ places */
static void page_object(u32 k, u32 id, void (*draw)(u32), void (*msg)(u32, const u32 *), void (*left)(u32))
{
    u32 *p = pages[k], at = TABLE + 4 * (54 + k);
    p[0] = id;
    p[1] = PLANES4;
    p[0x414 / 4] = (u32)msg;
    p[0x41C / 4] = p[0x420 / 4] = (u32)draw;
    p[0x42C / 4] = (u32)left;
    p[0x438 / 4] = 0xFFFFFFFF;
    p[0x444 / 4] = 0xF;                                  /* argument of the draw function: the four planes */
    MEM32(VIEW + at) = (u32)p;
    dcache_drop(at, at + 3);
}

#define SAVE "push {r0-r3, r12, lr}\n"
#define BACK "pop {r0-r3, r12, lr}\n"
#define F(name) ".global " #name "\n" #name ": "
__asm__(".text\n"
        /* 5A4B8, 5A530: blx r4 in the screen task; r0 = argument */
        F(filter_v) SAVE "mov r0, r4\n bl may_draw\n cmp r0, #0\n" BACK "bxeq lr\n bx r4\n"
        /* 37788: b 215EF0; r0 = packet */
        F(finder_v) SAVE "bl finder\n" BACK "b picture_packet\n"
        /* 12E260, a photo is finished: bl get_prop(6E) = how long it is shown */
        F(review_v) "push {lr}\n bl get_prop\n" SAVE "bl roll_on\n cmp r0, #0\n" BACK "movne r0, #0\n pop {pc}\n"
        /* 132D9C, first word of the photo screen's message function */
        F(official_msg) "push {r4-r7, r10, lr}\n b photo_page_2\n");
extern void filter_v(void), finder_v(void), review_v(void);
const struct { u32 at, old, op, to; } page_patches[] = {
    {0x132D9C, 0xE92D44F0, 0xEA000000u, (u32)photo_msg},
    {0x05A4B8, 0xE12FFF34, 0xEB000000u, (u32)filter_v},
    {0x05A530, 0xE12FFF34, 0xEB000000u, (u32)filter_v},
    {0x037788, 0xEA0779D8, 0xEA000000u, (u32)finder_v},
    {0x11FEB0, 0xEB03D80E, 0xEB000000u, (u32)review},
    {0x12E260, 0xEB00A409, 0xEB000000u, (u32)review_v},
};
#define N (sizeof page_patches / sizeof page_patches[0])

void pages_install(void)                                 /* worker task, once; all or nothing */
{
    u32 k, at;
    for (k = 0; k < N; k++)
        if (MEM32(VIEW + page_patches[k].at) != page_patches[k].old)
            return;
    if (MEM32(VIEW + TABLE + 4 * 53) == 0 || MEM32(VIEW + TABLE + 4 * 54) || MEM32(VIEW + TABLE + 4 * 55))
        return;
    tapped = now_ms() - 1000;
    page_object(0, PAGE_ROLL, choose_draw, choose_msg, choose_left);
#if HAVE_TWO
    page_object(1, PAGE_DONE, done_draw, done_msg, done_left);
#else
    page_object(1, PAGE_DONE, done_draw, done_msg, 0);
#endif
    dis_dsp();
    k = MEM32(0xC15147C8);                               /* the module comes during a press: 1 half, 2 through, 3 half again, 4 let go */
    half = k - 1 < 3;
    full = k == 2;
    for (k = 0; k < N; k++) {
        at = page_patches[k].at;
        MEM32(VIEW + at) = page_patches[k].op | ((page_patches[k].to - at - 8) >> 2 & 0xFFFFFF);
        dcache_drop(at, at + 3);
    }
    icache_flush();
    ena_dsp();
    installed = 1;
}
