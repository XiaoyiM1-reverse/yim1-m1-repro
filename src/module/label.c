/* Two labels in the top bar of the photo screen, a tap on one of them changes its state.
 * LIVE: white = Live Photo on, green = the clip of the last photo is still being recorded or stored, grey with a slash = off.
 * DATE: white = the date is printed into the photos, grey with a slash = off (as on a fresh camera).
 * Both look off with HDR, DATE also with RAW files only: such photos are made another way and get neither.
 * State: the official settings store has one word for every property number.  Numbers 5A and 5C are not used by the program: no
 * default, no unpacking, no user.  Their words are loaded at every start and written like all other settings. */
#include "xh.h"
#include "liveicon.h"
#include "dateicon.h"

#define PLANE MEM8(0xC09B7F0A)                           /* plane of the icons in the live view */
/* the same questions the official redraw 12A3EC asks before it draws the normal icons */
#define SHOWN (!MEM32(0xC15147B4) && !MEM8(0xC1514787) && MEM32(0xC15147C0) != 2 && MEM32(0xC09C306C) == 1)

#define LIVE 0u
#define DATE 1u
#define SIGNS 2u
#define Y 6u
/* the official program uses the bar up to x = 223 (ISO, flash) and clears it from 400 on (12EA9C); nothing official reacts above line 60 */
static const struct {
    u32 word[2];                                         /* text */
    const u32 (*icon)[ICON][2];                          /* off, on */
    u32 item;                                            /* 52AAD4[5A], 52AAD4[5C], for store_item() */
    u16 x, text, w, zx0, zx1;                            /* place of icon and word, width of both, touch zone */
} signs[SIGNS] = {
    {{0x4556494C, 0}, icons, 0x8200001Du, 318, 349, 81, 315, 425},
    {{0x45544144, 0}, date_icons, 0x8200001Fu, 224, 250, 88, 221, 315},
};
#define ZY1 44                                           /* the sign of 2 in 1 and effects begins at 46 */

struct ascii { u32 text[8]; u16 x, y, w, h; u32 font; };

static volatile u32 drawn;                               /* what the screen shows, a digit (4 bits) for a label: 0 nothing yet, 1 off, 2 on, 3 recording; then 2 in 1, effects */
extern void chip(u32 icons, u32 what);                   /* pages.c */

static u32 wanted(void)
{
    u32 d = DATE_WORD == DATE_ON && !RAW_ONLY ? 0x20 : 0x10;
    return (HDR ? 0x11 : d | (live_on() ? 2 + clip_busy() : 1)) | two_shown() << 8 | fx_shown() << 12;
}

/* Icon pixels are palette numbers, stored the way 47B80 stores the pixels of letters: single bytes, uncached. */
static void label(u32 k, u32 state)
{
    static const u8 col[3][4] = {{0, 0x26, 0xA9, 0xC9}, {0, 0x26, 0xCE, 0xDB}, {0, 0x26, 0x7C, 0x9E}};       /* grey, white, green */
    struct ascii o;
    u32 x, y, p, a = VIEW + 4 * plane_word(PLANE) + 720 * Y + signs[k].x;
    for (y = 0; y < ICON; y++, a += 720)
        for (x = 0; x < ICON; x++) {
            p = signs[k].icon[state != 1][y][x >> 4] >> 2 * (x & 15) & 3;
            if (p)
                MEM8(a + x) = col[state - 1][p];
        }
    o.text[0] = signs[k].word[0];
    o.text[1] = 0;
    o.x = signs[k].text;
    o.y = 8;
    o.w = o.h = 0;
    o.font = 1;
    draw_ascii(PLANE, &o, state != 1 ? 0 : 2);
}

/* in the full redraws, behind the official top bar, between their begin and end */
void live_bar(void)
{
    u32 w = wanted();
    label(LIVE, w & 15);
    label(DATE, w >> 4 & 15);
    if (w >> 8)
        chip(PLANE, w >> 8);
    drawn = w;
    if (live_on())
        start_soon();                                    /* record from the moment the photo screen is there */
}

/* in the screen task, on request: the labels that have changed */
static void redraw(u32 arg)
{
    u32 k, w = wanted(), d = w ^ drawn;
    (void)arg;
    if (PAGE_NOW != PHOTO_PAGE || !SHOWN || photo_shown())
        return;
    osd_begin();
    for (k = 0; k < SIGNS; k++)
        if (d >> 4 * k & 15) {
            fill_rect(PLANE, signs[k].x, 0, signs[k].w, 38, 0xE5);
            label(k, w >> 4 * k & 15);
        }
    if (d >> 8)
        chip(PLANE, w >> 8);
    drawn = w;
    osd_end();
}

/* Main loop of the camera's main task, about every 100 ms while the live view is on.  osd_request waits until the screen task has
 * done it and keeps only one request; the official program calls it from this task and from the user interface task, nobody else may. */
void gui_tick(void)
{
    u32 q[3];
    pages_tick();
    if (PAGE_NOW != PHOTO_PAGE || roll_on() || !SHOWN || drawn == wanted() || photo_shown())
        return;
    q[0] = (u32)redraw;
    q[1] = 0xF;                                          /* the four planes: without their bits nothing is drawn or copied to the display */
    q[2] = 0;
    osd_request(q);
    /* A single picture ends the repeated one of the page (exposure values, histogram, pictures left).  The official pages ask for it anew behind
     * every picture of theirs, 14B480; the same here. */
    if ((q[0] = MEM32(0xC15149E0))) {
        q[1] = MEM32(0xC15149E8);
        q[2] = 1;
        osd_request(q);
    }
}

/* in the worker task, as the last lines of every official setting job (4475C); *item = which word */
static void save_job(u32 *item)
{
    store_item(1, *item);
    store_commit();
    if (*item == signs[LIVE].item && live_on())
        start();
}

static u32 inside(u32 k, u32 xy)
{
    s32 x = (s16)xy, y = (s32)xy >> 16;
    return x >= signs[k].zx0 && x < signs[k].zx1 && y >= 0 && y < ZY1;
}

/* a tap on the photo screen, user interface task; 1 = it was for us.  n and xy tell where the finger came down.  Where it was
 * lifted stands in the second block of the official touch history: a finger that slides out of the label (or down from the edge)
 * changes nothing. */
#define LIFTED MEM32(0xC1424634)
u32 tapped(u32 item, u32 n, u32 xy)
{
    u32 k, v;
    if (item || n != 1 || PAGE_NOW != PHOTO_PAGE || roll_on() || !SHOWN || HDR)
        return 0;
    for (k = 0; k < SIGNS; k++)
        if (inside(k, xy) && inside(k, LIFTED)) {
            if (k == LIVE)
                SWITCH = SWITCH != LOFF ? LOFF : 0;
            else if (RAW_ONLY)
                return 0;
            else
                DATE_WORD = DATE_WORD == DATE_ON ? 0 : DATE_ON;
            v = signs[k].item;
            file_job(save_job, &v, 4);
            return 1;
        }
    return 0;
}
