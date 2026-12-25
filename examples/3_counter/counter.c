/* Example: how many times the shutter was released since the module came into the memory, shown in the bottom bar of the photo screen.
 *
 * Three functions in three different tasks of the camera:
 *   counter_shot  worker task (26A64), before every photo
 *   counter_draw  screen task (28778), inside begin and end of the official full redraw of the photo screen
 *   counter_tick  main task (DBAC), about every 100 ms while the live view is on: one of the two tasks that may ask the screen task for a drawing
 * They share two words of memory.  A word is written at once, so no lock is needed as long as only one task writes it. */
#include "xh.h"

#define ICONS MEM8(0xC09B7F0A)                           /* plane of the icons in the live view; E5 = transparent */
#define SHOWN (!MEM32(0xC15147B4) && !MEM8(0xC1514787) && MEM32(0xC15147C0) != 2 && MEM32(0xC09C306C) == 1)      /* as in label.c: the normal photo screen */
#define X 392u                                           /* free in every state of the bottom bar: x 390..535, y 442..479; the number of pictures left begins at 536 */
#define Y 447u
#define W 140u
#define H 28u

static volatile u32 shots;                               /* written by the worker task only; 0 at every start of the module */
static volatile u32 drawn;                               /* written by the screen task only: what the screen shows */

void counter_shot(void)
{
    shots++;
}

static void put(u32 n)
{
    struct { u32 text[8]; u16 x, y, w, h; u32 font; } o; /* what draw_ascii wants */
    char *t = (char *)o.text;
    u32 k, d;
    for (k = 0; k < 8; k++)
        o.text[k] = 0;
    for (k = 0; k < 5; k++)
        t[k] = "SHOT "[k];
    for (d = 1000; d > 1 && n < d; )                     /* the processor has no division: "/ 10" becomes a multiplication, "/ d" does not, see div32 */
        d /= 10;
    for (; d; d /= 10)
        t[k++] = '0' + div32(n, d) % 10;
    o.x = X;
    o.y = Y;
    o.w = o.h = 0;                                       /* 0 = as large as the text */
    o.font = 1;
    draw_ascii(ICONS, &o, 0);                            /* 0 = white with a dark edge */
}

void counter_draw(void)
{
    drawn = shots;
    if (drawn)
        put(drawn % 10000);
}

static void again(u32 unused)
{
    (void)unused;
    osd_begin();
    fill_rect(ICONS, X, Y, W, H, 0xE5);
    counter_draw();
    osd_end();
}

void counter_tick(void)
{
    u32 q[3];
    if (PAGE_NOW != PHOTO_PAGE || roll_on() || !SHOWN || drawn == shots || photo_shown())
        return;
    q[0] = (u32)again;
    q[1] = 0xF;
    q[2] = 0;
    osd_request(q);                                      /* waits until it is drawn */
    if ((q[0] = MEM32(0xC15149E0))) {                    /* a single drawing ends the repeated one of the page (exposure values, pictures left): start it again, as label.c does */
        q[1] = MEM32(0xC15149E8);
        q[2] = 1;
        osd_request(q);
    }
}
