/* Film effects in the finished photo: grain, light leak, halation, expired film, dark corners; chosen on the third tab of our page.
 *
 * When: photo encoder's task, first of all that happens in stamp.c's hook at 121AD4: before 2 in 1 takes its half, before the date (its light must stay
 * clean) and before the JPEG.  Only photos from the sensor, as the date.  Not for a series (its photos would queue up) and not for 50 megapixels.
 * How long: one to three seconds of pure calculation for 20 megapixels (estimate, notes/module_filters.md).  Meanwhile the next photos are taken as
 * always, there are two sets of picture memory; every few milliseconds the task steps aside.
 * The JPEG hardware is free meanwhile: the recorder of the Live Photos goes on (encoder_calm(), clip.c). */
#include "xh.h"

#define KEYS MEM32(0xC15147C8)                           /* shutter: 0 nothing, 1 half, 2 through, 3 half again, 4 let go */
static volatile u32 since;                               /* last pause */
static void breathe(void)
{
    if (now_ms() - since < (KEYS & 1 ? 4u : 8u))         /* half pressed: the interface task gets more time.  Not when pressed through: the exposure may wait for the end of this */
        return;
    dly_tsk(1);
    since = now_ms();
}
#define FX_PAUSE(k) breathe()
#include "fx.c"

/* 608 KB that nothing in the program names: C1B32900..C1BFFFFF lies between the stacks and the log (notes/net_space.md 6, notes/module_filters.md).
 * To be on the safe side a check sum tells whether anybody else writes there; if so there are no effects. */
#define WORK ((struct work *)0xC1B40000u)
_Static_assert(sizeof(struct work) <= 0x99000, "behind it lies the sound of a waiting clip, SIDE in clip.c");
static volatile u32 known, value, stolen;
static volatile u32 fx_count, fx_last, fx_longest, fx_foreign;
static volatile u32 dice;

static u32 sum(void)
{
    const u32 *p = (const u32 *)WORK, *e = p + sizeof(struct work) / 32 * 8;
    u32 s = 0;
    for (; p < e; p += 8)
        s = (s << 1 | s >> 31) + (p[0] ^ p[1]) + (p[2] ^ p[3]) + (p[4] ^ p[5]) + (p[6] ^ p[7]);
    return s;
}
void fx_watch(void) { value = sum(); known = 1; }        /* worker task, the module has come */
void fx_forget(void) { known = stolen = 0; }             /* switched on again */

u32 fx_robbed(void) { return stolen; }
u32 fx_refused(void)                                     /* photos that are made in the usual way, and not a series of them */
{
    return stolen ? NO_MEMORY : slot_now() > 4 || MOVIE || panorama() ? NO_MODE : HDR ? NO_HDR : RAW_ONLY ? NO_JPG : TOO_LARGE ? NO_LARGE : get_prop(PROP_LAPSE) == 1 ? NO_LAPSE :
           get_prop(PROP_DRIVE) == 1 ? NO_DRIVE : FINE;                   /* a time lapse has to keep its pace */
}
u32 fx_shown(void) { return setup() & S_FX && !fx_refused(); }

/* an exposure begins, in the task that writes its time: what this photo gets; "now and then" is decided here: the first photo of a roll and every fourth */
u32 fx_exposed(void)
{
    u32 s = setup(), how = (s & S_FX) >> 4;
    if (!how || fx_refused())
        return 0;
    dice = (dice + now_ms()) * 1664525u + 1013904223u;
    if ((s >> S_LEAK & 3) == 1 && dice >> 30 && !(roll_on() && roll_taken() <= 1))
        how &= ~(3u << (S_LEAK - 4));
    return how;
}

#define R(o) MEM32(rec + (o))
static u32 inside(u32 at, u32 line, u32 lines) { return at - 0x44625800u <= 0x18BDE400u - 2 * line * lines && !(at & 3); }       /* the photos' memory, not cached */
void fx_record(u32 rec)
{
    u32 info = R(0xA50), how, t, line = R(0xC04), lines = R(0xC08), vw = R(0xC7C), vh = R(0xC80), tw = R(0xCFC), th = R(0xD00);
    struct set s;
    struct pic m, v;
    if (!info || !R(0x118C) || R(0xBF4) != 2 || !((how = stamp_wanted(info)) & 0x7F00))
        return;
    m.w = (s32)R(0xBFC), m.h = (s32)R(0xC00), m.line = (s32)(line >> 1);
    if (m.w < 320 || m.w > 8160 || m.h < 240 || m.h > 6120 || (m.w | line) & 15 || line > 8160 || lines > 6120 || R(0xC0C) + (u32)m.w > line || R(0xC10) + (u32)m.h > lines || R(0xC0C) & 1 ||
        vw < 320 || vw > 1920 || vw & 7 || vh < 240 || vh > 1088 || tw < 80 || tw > 160 || tw & 3 || th < 60 || th > 120 ||
        !inside(R(0xBF0), line, lines) || !inside(R(0xC70), vw, vh) || !inside(R(0xCF0), 160, 120))
        return;
    m.at = (u32 *)(R(0xBF0) + 2 * (R(0xC10) * line + R(0xC0C)));           /* the 3:4 part only, if the photo is cut */
    v.at = (u32 *)R(0xC70), v.w = (s32)vw, v.h = (s32)vh, v.line = (s32)(vw >> 1);
    if (stolen)
        return;
    if (known && sum() != value) {
        stolen = 1;
        fx_foreign++;
        return;
    }
    s.grain = how >> 8 & 3, s.size = 1, s.leak = how >> 10 & 3, s.hal = how >> 12 & 1 ? 2 : 0, s.old = how >> 13 & 1 ? 2 : 0, s.vig = how >> 14 & 1 ? 2 : 0, s.glow = 0;
    s.seed = MEM32(info) + 7919 * ++fx_count;
    if (s.leak)
        s.leak = 1 + (s.seed * 40503u >> 13 & 1);        /* not all alike */
    s.top = !!(how & WITH_PAIR);                         /* 2 in 1 takes the middle: light from left or right would be cut off there */
    t = since = now_ms();
    encoder_calm(1);
    fx_photo(WORK, &s, &m, &v, (u32 *)R(0xCF0), (s32)tw, (s32)th);
    encoder_calm(0);
    t = now_ms() - t;
    fx_last = t;
    if (t > fx_longest)
        fx_longest = t;
    fx_watch();
}
void fx_report(u32 *to)                                  /* index of a clip: how long did it take on the real camera? */
{
    to[0] = fx_count, to[1] = fx_last, to[2] = fx_longest, to[3] = fx_foreign, to[4] = MEM32(0xC140000C);         /* 16 x turns of a delay loop in a microsecond + 15 */
}
