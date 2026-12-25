/* 2 in 1: two photos side by side in a third file, like the X half's lever; and the contact sheet of a film roll.
 *
 * The room: 49 MB at the end of the photos' work area, 18E00000..1BCEB3FF.  The program reads the end of that area at every half press and every
 * press from five numbers in its code; while 2 in 1 is possible they say 18E00000, otherwise what 3.2-f2 has there (with the smaller area the
 * camera takes no photo of 50 megapixels at all).  They are changed in the worker task only, which also runs the presses, and only while no photo
 * is on its way.  Playback, movies and switching off destroy the picture that waits there: a check sum tells, and the pair begins anew.
 *
 * Pair, all in the task of the photo encoder:
 *   121AD4  the finished main picture lies in memory, no JPEG yet.  two_take(): its 3:4 part from the middle goes through the scaler into one half
 *           of the canvas; then the date is printed (stamp.c) and the official function 121388 makes the file as always.
 *           After photo 2 two_jpeg() calls 121388 once more, the photo's record leading to our three pictures and our places for that time:
 *           so EXIF data, small picture and thumbnail are official.
 *   121C08  (bl 11BE48) right behind the photo's own message to the save task: ours follows.  Not later: the next thing the encoder does is to say that it has
 *           finished, and then a waiting "finish" (playback, menu) may close the save task.
 *
 * Contact sheet, in the worker task: every photo of the camera carries a small JPEG of 1080 lines; that one is read, decoded in full size (needs only
 * the JPEG hardware, the live view goes on) and scaled into its cell. */
#include "xh.h"

#define RES 0x18E00000u
#define END 0x1BCEB400u                                  /* official pictures of other modes begin here */
#define OFFICIAL_END 0x1D203C00u                         /* 3.2-f2 */
#define CANVAS RES                                       /* up to 5184 x 3456, 4:2:2 */
#define CW 5184u
#define CH 3456u
#define PREV (CANVAS + CW * CH * 2)                      /* 1616 x 1080 */
#define THUMB (PREV + 0x355000u)                         /* 160 x 120 */
#define OUT (THUMB + 0xA000u)                            /* the parts of the file, main JPEG last with all the room that is left */
#define OUT_SMALL (OUT + 0x68C00u)
#define OUT_THUMB (OUT_SMALL + 0x49000u)
#define OUT_MAIN (OUT_THUMB + 0x3000u)
#define CAP ((END - OUT_MAIN - 0x1000u) & ~0xFFFu)       /* 9.1 MB; the official limits are 5.0, 10.1 or 14.9 MB, depending on the quality setting */

#define BOX MEM32(0xC140E790)                            /* messages to the save task */
#define POOL MEM32(0xC140E864)                           /* their blocks: 4, with RAW+JPEG 3, in the qualities Fine and Super Fine only 2 */
static u32 free_blocks(void) { u32 id = POOL; return id - 1 < 100 ? MEM32(0xC15D086C + 56 * id) : 0; }        /* the kernel's own count */
#define ON_THEIR_WAY MEM32(0xC1513908)                   /* photos between exposure and card; the save task lowers it */
#define FREE_KB MEM32(0xC14010E4)
#define SAVELOCK MEM32(0xC140E5CC)
#define BLACK 0x80008000u                                /* a word = two pixels Cb, Y, Cr, Y */
#define WHITE 0x80FF80FFu
#define R(o) MEM32(rec + (o))

extern s32 photo_jpeg(u32 *table, u32 msg2, u32 n, u32 rec, u32 *pics, u32 opt, u32 zero);     /* 121388 */
extern s32 scale(u32 src, u32 sline, u32 slines, u32 x, u32 y, u32 cw, u32 ch, u32 dst, u32 dline, u32 left, u32 ow, u32 oh);        /* half.c, 0 = ok */
extern void bar(u32 pic, u32 pline, u32 rows, u32 x, u32 w, u32 word);
extern void stamp_canvas(u32 info, u32 at, u32 w, u32 h, u32 tilt);                            /* stamp.c */
extern s32 get_block(u32 pool, u32 **block, s32 ms), free_block(u32 pool, u32 *block);
extern s32 snd_msg(u32 box, u32 *msg);
extern void job_state(u32 *msg, u32 begins);             /* the save task has something to do / has done it */
extern void bytes_wait(u32 *tables, u32 less);
extern void photo_work_end(void);                        /* 12200C: waits for the save task and gives the photos' memory blocks back, as before playback */

static volatile u32 have, under, joining, pairing, asked, away;
/* have: a half waits in the canvas.  under: photos of pairs between exposure and canvas.  joining: from photo 2 until the file is on the card. */
static volatile u32 sent, written;                       /* our files: given to the save task, done by it */
static u32 complete, side, tilt, pw, ph, sum;            /* the pair: half of photo 1 (1 = right), its orientation, size of a half, check sum of photo 1 */
static u32 *pend;                                        /* our message, waiting for photo 2's own to go first */

/* ------------------------------------------------------------------------------------------------- the room */
static const u32 ends[5] = {0x8F9BC, 0x908C8, 0x9D55C, 0x9F3AC, 0x911E8};  /* the first two in bytes, the others in words */
static u32 low(void) { return MEM32(VIEW + 0x8F9BC) == RES; }
static void set_end(u32 to_low)                          /* worker task */
{
    u32 k, from = to_low ? OFFICIAL_END : RES, to = to_low ? RES : OFFICIAL_END;
    for (k = 0; k < 5; k++)
        if (MEM32(VIEW + ends[k]) != (k < 2 ? from : from >> 2))
            return;
    for (k = 0; k < 5; k++) {
        MEM32(VIEW + ends[k]) = k < 2 ? to : to >> 2;
        dcache_drop(ends[k], ends[k] + 3);
    }
}

/* KB that a photo may need: with RAW 30 + 15 MB, JPEG 15 MB */
#define PHOTO_KB (MEM8(0xC1401190) ? 0xC000u : 0x4000u)
/* Two photos, the file made of them, and one photo more that may be pressed meanwhile: a pair is not begun when the card has less room. */
u32 two_fits(void) { return have || under || joining || FREE_KB >= 3 * PHOTO_KB + 0x4000; }

u32 two_possible(void)                                   /* one photo for one press, made in the usual way */
{
    return setup() & S_TWO && two_fits() && !roll_on() && !RAW_ONLY && !TOO_LARGE && slot_now() <= 4 && !HDR && !MOVIE && !panorama() && !MEM8(0xC1401144) &&
           get_prop(PROP_DRIVE) != 1 && get_prop(PROP_LAPSE) != 1 && !get_prop(PROP_AEB) && !get_prop(PROP_WBB);
}

static void area_job(u32 *unused)                        /* worker task */
{
    u32 p = two_possible();
    (void)unused;
    if (p != low() && photos_rest())
        set_end(p);
    asked = 0;
}

/* a press begins, worker task, before photo_job */
void two_before(void)
{
    u32 k, p = two_possible();
    for (k = 0; p != low() && !photos_rest() && k < 300; k++)            /* only right after 2 in 1 or the picture size has been changed */
        dly_tsk(10);
    if (photos_rest()) {
        under = 0;
        joining = 0;
        written = sent;
        if (p != low())
            set_end(p);
    }
    pairing = p && low();
    if (!p)                                              /* a burst or the like in between: the half that waits belongs to another picture */
        have = 0;
}
void two_after(void) { pairing = 0; }

u32 two_exposed(void)                                    /* an exposure begins; what to remember for this photo */
{
    if (!pairing)
        return 0;
    dis_dsp();
    under++;
    ena_dsp();
    return WITH_PAIR;
}

/* ------------------------------------------------------------------------------------------------- the pair */
static u32 check(void)                                   /* a word of every line of the half that waits */
{
    u32 k, i = 0, s = 0;
    volatile u32 *p = (volatile u32 *)(VIEW + CANVAS) + (side ? pw >> 1 : 0);
    for (k = 0; k < ph; k++, p += pw) {                  /* a line of the canvas: 2 * pw pixels = pw words */
        s = (s << 1 | s >> 31) + p[i];
        i += 37;
        if (i >= pw >> 1)
            i -= pw >> 1;
    }
    return s;
}

static u32 half(u32 rec)                                 /* the middle of this photo into its half of the canvas; how many are there then */
{
    u32 info = R(0xA50), w = R(0xBFC), h = R(0xC00), cw = (h * 3 >> 2) & ~15u, x, s, first = !have;
    if (!R(0x118C) || R(0xBF4) != 2 || !low() || cw > w || h < 1024)       /* not from the sensor, or not 4:2:2 */
        return have;
    if (!first && check() != sum)
        first = 1;
    if (first) {
        ph = (h > CH ? CH : h) & ~31u;
        pw = ph * 3 >> 2;
        tilt = MEM32(info + 0xB2C);                      /* 3: upside down, 8: turned so that the left edge of the stored picture is below */
        side = !!(setup() & S_RIGHT) ^ (tilt == 3 || tilt == 8);
        s = side;
    } else
        s = !side;
    x = R(0xC0C) + (((w - cw) >> 1) & ~1u);
    if (scale(R(0xBF0), R(0xC04), R(0xC08), x, R(0xC10), cw, h, CANVAS, 2 * pw, s ? pw : 0, pw, ph))
        return !first;                                   /* this photo does not count */
    if (!first)
        return 2;
    sum = check();
    return 1;
}

/* the main picture is complete, no date on it and no JPEG yet */
void two_take(u32 rec)
{
    u32 n;
    complete = 0;
    if (!R(0xA50) || !(stamp_wanted(R(0xA50)) & WITH_PAIR))
        return;
    n = half(rec);
    dis_dsp();                                           /* all at once: the sign on the screen reads them */
    if (under)
        under--;
    have = n == 1;
    if (n == 2)
        joining = complete = 1;
    ena_dsp();
}

static u32 card_room(void)                               /* KB on the card that no photo needs: the ones on their way and one that may be pressed right now come first */
{
    u32 need = (ON_THEIR_WAY + 1) * PHOTO_KB, kb = FREE_KB;
    return kb > need ? kb - need : 0;
}

static u32 join(u32 msg2, u32 n, u32 rec, u32 *pics, u32 opt)              /* 1 = the message waits in pend */
{
    static const u8 changed[] = {0, 3, 4, 0x20, 0x23, 0x24, 0x40, 0x45, 0x46};             /* words of the picture sets that 121388 looks at */
    u32 w = 2 * pw, k, line = setup() >> S_LINE & 3, info = R(0xA50), keep[sizeof changed], place[4], limit[3], ew, eh, turn, *m = 0;
    k = (w * 243 >> 16) * 2 & ~3u;                       /* 48 of 5184: hardly 1 % */
    if (line == 1 || line == 2)
        bar(CANVAS, w, ph, (w - k) >> 1, k, line == 1 ? WHITE : BLACK);
    if (stamp_wanted(info) & WITH_DATE)
        stamp_canvas(info, VIEW + CANVAS, w, ph, tilt);
    if (scale(CANVAS, w, ph, 0, 0, w, ph, PREV, 1616, 0, 1616, 1080))
        return 0;
    bar(THUMB, 160, 120, 0, 160, BLACK);
    if (scale(PREV, 1616, 1080, 0, 0, 1616, 1080, THUMB + 7 * 320, 160, 0, 160, 106))
        return 0;
    for (k = 0; written != sent && k < 6000; k++)        /* the pair before this one still lies in OUT */
        dly_tsk(10);
    for (k = 0; !free_blocks() && k < 6000; k++)         /* this photo has one itself; what the next one needs is waited for in two_room() */
        dly_tsk(10);
    if (written != sent || card_room() < 0x4000 || !free_blocks() || get_block(POOL, &m, 0) < 0 || !m)
        return 0;
    dis_dsp();
    ON_THEIR_WAY++;                                      /* counts as a photo from here on: a press gets what is left on the card */
    ena_dsp();
    for (k = 0; k < 0x2D; k++)
        m[k] = 0;
    m[1] = 1;                                            /* a photo: table of its parts at m + 3 */
    m[2] = MEM32(info);

    for (k = 0; k < sizeof changed; k++)
        keep[k] = pics[changed[k]];
    for (k = 0; k < 4; k++)
        place[k] = R(0x113C + 4 * k);
    limit[0] = MEM32(opt + 0x70), limit[1] = MEM32(opt + 0xE4), limit[2] = MEM32(opt + 0x158);
    ew = MEM32(opt + 8), eh = MEM32(opt + 12), turn = MEM32(info + 0xB2C);
    pics[0] = VIEW + CANVAS, pics[3] = w, pics[4] = ph;
    pics[0x20] = VIEW + PREV, pics[0x23] = 1616, pics[0x24] = 1080;
    pics[0x40] = VIEW + THUMB, pics[0x45] = 160, pics[0x46] = 120;
    R(0x113C) = VIEW + OUT, R(0x1140) = VIEW + OUT_MAIN, R(0x1144) = VIEW + OUT_SMALL, R(0x1148) = VIEW + OUT_THUMB;
    if (limit[0] > CAP)                                  /* the official search for the quality keeps to it */
        MEM32(opt + 0x70) = CAP;
    if (limit[1] > 0x48000)
        MEM32(opt + 0xE4) = 0x48000;
    if (limit[2] > 0x2C00)
        MEM32(opt + 0x158) = 0x2C00;
    MEM32(opt + 8) = w, MEM32(opt + 12) = ph;            /* what EXIF says */
    MEM32(info + 0xB2C) = tilt;
    photo_jpeg(m + 3, msg2, n, rec, pics, opt, 0);
    MEM32(info + 0xB2C) = turn;
    MEM32(opt + 8) = ew, MEM32(opt + 12) = eh;
    MEM32(opt + 0x70) = limit[0], MEM32(opt + 0xE4) = limit[1], MEM32(opt + 0x158) = limit[2];
    for (k = 0; k < 4; k++)
        R(0x113C + 4 * k) = place[k];
    for (k = 0; k < sizeof changed; k++)
        pics[changed[k]] = keep[k];
    if (!m[11] || !m[12]) {                              /* no header or no picture */
        free_block(POOL, m);
        dis_dsp();
        ON_THEIR_WAY--;
        ena_dsp();
        return 0;
    }
    m[0x84 / 4] = 0, m[0x88 / 4] = (u32)two_written;     /* called when the file is closed */
    bytes_wait(m + 3, 0);
    pend = m;
    return 1;
}

s32 two_jpeg(u32 *table, u32 msg2, u32 n, u32 rec, u32 *pics, u32 opt, u32 zero)
{
    s32 r = photo_jpeg(table, msg2, n, rec, pics, opt, zero);
    if (complete && !join(msg2, n, rec, pics, opt))
        joining = 0;
    complete = 0;
    return r;
}

void two_send(void)                                      /* 121C08: photo 2's message is in the box */
{
    u32 *m = pend;
    if (!m)
        return;
    pend = 0;
    sent++;
    job_state(m, 1);
    if (snd_msg(BOX, m)) {                               /* never seen: no such box */
        ON_THEIR_WAY--;
        two_written(0);
    }
}

void two_written(u32 *unused)                            /* save task */
{
    (void)unused;
    written++;
    if (written == sent)
        joining = 0;
}

/* Encoder's task, a message has come: with ours in the box a block may be missing, and the official code stops the camera then (error D7).  Without
 * ours there is always one.  Not "until ours is written": the save task says so a moment before it gives the block back. */
void two_room(void)
{
    u32 k;
    for (k = 0; k < 6000 && (s32)POOL > 0 && !free_blocks(); k++)
        dly_tsk(10);
}

void two_fresh(void)                                     /* begin with photo 1; user interface task */
{
    have = under = joining = asked = 0;
    if (photos_rest()) {
        pend = 0;
        written = sent;
    }
}

u32 two_shown(void)
{
    u32 n, rest = photos_rest();
    if (!two_possible())                                 /* switched on, but: RAW only, 50 megapixels, HDR, continuous shooting, card nearly full */
        return setup() & S_TWO && !roll_on() && slot_now() <= 4 ? 4 : 0;
    n = have + (rest ? 0 : under);
    return n & 1 ? 2 : n || (joining && !rest) ? 3 : 1;
}

void two_tick(void)                                      /* main task, about every 100 ms while the live view is on */
{
    u32 d = 0, t = now_ms();
    if (roll_on())                                       /* a half from before the roll does not wait for the time after it */
        have = 0;
    if (two_possible() != low() && (!asked || t - asked > 3000) && photos_rest()) {
        asked = t | 1;
        file_job(area_job, &d, 4);
    }
    if (PAGE_NOW != PHOTO_PAGE)
        away = 1;
    else if (away) {                                     /* back from playback, a menu, a movie: is the half still there? */
        away = 0;
        if (have && photos_rest() && check() != sum)
            have = 0;
    }
}

/* ------------------------------------------------------------------------------------------------- contact sheet */
#define HEAD 0x7808u                                     /* SOI, APP1 (EXIF), APP2 (MPF) of the camera's files */
#define HEADS OUT                                        /* two of them, 8000 each */
#define FILEBUF (OUT + 0x10000u)                         /* small JPEG of a photo; at the end the sheet's own small JPEG and thumbnail */
#define PIC (FILEBUF + 0x80000u)                         /* decoded, up to 1920 x 1088; at the end the sheet's JPEG */
#define MPF 0x6810u                                      /* what the offsets in APP2 count from */
extern s32 jpeg_request(u32 *ctrl, u32 *addr, u32 *size, u32 *result);     /* 2D08AC */
extern u32 jpeg_size(u32 at, u8 *kind, u32 zero);        /* 2832E4: height << 16 | width, -1 = no JPEG */
extern void file_folder(u32 a);                          /* 333BC: look for folder and highest number on the card */
extern s32 file_new(u32 a, u32 name, u32 zero);          /* F1BA4 */
extern s32 file_part(u32 at, u32 n, u32 so_far);         /* F3AA0 */
extern void pictures_left(void), number_used(void);      /* 808CC, 339CC */
extern s32 card_look(void);                              /* F28CC */
extern u32 clock_now(void);
extern void digit_shades(u32 d, u8 *to, u32 *w, u32 *h); /* pages.c */

struct sheet sheet;
static u32 cols, cell_w, cell_h, box_w, box_h;

static u32 word(u32 at) { return MEM8(at) | MEM8(at + 1) << 8 | MEM8(at + 2) << 16 | (u32)MEM8(at + 3) << 24; }
static void put_word(u32 at, u32 v)
{
    u32 k;
    for (k = 0; k < 4; k++, v >>= 8)
        MEM8(at + k) = (u8)v;
}

/* the value of an entry in the EXIF data; t = beginning of the file, dir = place of the directory behind the TIFF header; 0 = none; tag 0: the place of the next directory */
static u32 field(u32 t, u32 dir, u32 tag)
{
    u32 k, n, p = t + 12 + dir;
    if (!dir || dir > 0x6000)
        return 0;
    n = MEM8(p) | MEM8(p + 1) << 8;
    if (n > 100)
        return 0;
    for (p += 2, k = 0; k < n; k++, p += 12)
        if (tag && (u32)(MEM8(p) | MEM8(p + 1) << 8) == tag)
            return p + 8;
    return tag ? 0 : p;
}

/* Only pictures whose width is a multiple of 16 are decoded without the image processor, which the live view needs.  A JPEG picture is made of such
 * blocks anyway: the small picture of a square photo, 1080 wide, gets the 1088 columns that it has into its header.  Returns the width, 0 = no JPEG. */
static u32 widen(u32 at, u32 n)
{
    u32 p = at + 2, m;
    while (p + 9 < at + n && MEM8(p) == 0xFF) {
        m = MEM8(p + 1);
        if (m == 0xC0) {
            m = ((MEM8(p + 7) << 8 | MEM8(p + 8)) + 15) & ~15u;
            MEM8(p + 7) = (u8)(m >> 8), MEM8(p + 8) = (u8)m;
            return m;
        }
        p += 2 + (MEM8(p + 2) << 8 | MEM8(p + 3));
    }
    return 0;
}

static void grid(u32 size, u32 upright)
{
    static const u16 g[6][5] = {{9, 576, 864, 540, 720}, {9, 576, 576, 384, 512}, {12, 432, 576, 384, 512},          /* 3:4 upright: 36, 54, 72 */
                                {6, 864, 576, 800, 512}, {9, 576, 576, 540, 512}, {9, 576, 432, 520, 360}};
    const u16 *p = g[(size > 54 ? 2 : size > 36 ? 1 : 0) + (upright ? 0 : 3)];
    cols = p[0], cell_w = p[1], cell_h = p[2], box_w = p[3], box_h = p[4];
}

static void digit(u32 d, u32 x, u32 y)                   /* amber on black, as the numbers on the edge of a film */
{
    u32 b[400], w, h, i, k, l, r;
    volatile u32 *p;
    for (i = 0; i < 400; i++)                            /* only the pixels that belong to the digit are written */
        ((volatile u32 *)b)[i] = 0;
    digit_shades(d, (u8 *)b, &w, &h);
    for (i = 0; i < h; i++) {
        p = (volatile u32 *)(VIEW + CANVAS + 2 * (CW * (y + i) + x));
        for (k = 0; k + 1 < w; k += 2) {
            l = ((u8 *)b)[w * i + k], r = ((u8 *)b)[w * i + k + 1];
            if (l | r)
                p[k >> 1] = (128 - 15 * (l + r)) << 24 | (l * 62) << 16 | (128 + 8 * (l + r)) << 8 | r * 62;
        }
    }
}

/* photo k of the roll into its cell; head = where its first 7808 bytes go; 1 = it is there */
static u32 photo(u32 k, u32 head, u32 size)
{
    char path[32];
    u32 h[4] = {0, 0, 0, 0}, r[2] = {0, 0}, c[6], a[5], z[19], o[2] = {0, 0}, i, n, at, w, hh, x, y, line, good = 0;
    u8 kind = 0;
    if (!roll_line(k, path) || file_open(h, path, 0))
        return 0;
    n = 0;
    if (!file_read(h, (void *)(VIEW + head), HEAD) && h[3] == HEAD && word(VIEW + head + 0x680C) == 0x0046504D) {     /* "MPF" */
        n = word(VIEW + head + 0x6856), at = word(VIEW + head + 0x685A) + MPF;
        if (n && n <= 0x80000) {
            h[1] = at, h[2] = 0;
            file_seek(h, 0, r);
            good = !file_read(h, (void *)(VIEW + FILEBUF), n) && h[3] == n;
        }
    }
    file_close(h);
    if (!good)
        return 0;
    i = 10u * (u32)(path[28] - '0') + (u32)(path[29] - '0') - 1;
    if (i < size)                                        /* its place on the roll; the list of a card that came later does not begin with photo 1 */
        k = i;
    at = jpeg_size(VIEW + FILEBUF, &kind, 0);
    w = at & 0xFFFF, hh = at >> 16;
    if (at == ~0u || !w || !hh || w > 1920 || hh > 1088 || hh & 7 || !(line = widen(VIEW + FILEBUF, n)))
        return 0;
    for (i = 0; i < 19; i++)
        ((volatile u32 *)z)[i] = 0;
    for (i = 0; i < 6; i++)
        ((volatile u32 *)c)[i] = 0;
    a[0] = FILEBUF, a[1] = PIC, a[2] = a[3] = a[4] = 0, z[6] = line, z[7] = hh;
    jpeg_request(c, a, z, o);
    if (o[0])
        return 0;
    if (!cols)
        grid(size, hh > w);
    if (w * box_h > hh * box_w)
        i = box_w, n = div32(hh * box_w, w) & ~1u;
    else
        n = box_h, i = div32(w * box_h, hh) & ~3u;
    for (y = 0, x = k; x >= cols; x -= cols)
        y += cell_h;
    x = x * cell_w + (((cell_w - i) >> 1) & ~1u);
    y += (cell_h - n - 44) >> 1;                         /* 10 lines of black, then the number, 34 high */
    if (scale(PIC, line, hh, 0, 0, w, hh, CANVAS + 2 * CW * y, CW, x, i, n))
        return 0;
    y += n + 10;
    if (++k > 9)
        digit(div32(k, 10), x, y), x += 24;
    digit(k - 10 * div32(k, 10), x, y);
    return 1;
}

/* The same steps as the save task takes for a photo (121DC4..121FAC); that one may have ended and cannot be asked. */
static u32 store_file(u32 seconds, const u32 (*part)[2], u32 parts)
{
    u32 k, so_far = 0, ok, lock = SAVELOCK;
    if (lock)
        sem_take(lock, 1, -1);
    MEM32(0xC1403E44) = seconds;                         /* 10AA28 */
    file_folder(0);
    ok = file_new(1, 0, 0) == 1;
    for (k = 0; ok && k < parts; so_far += part[k][1], k++)
        ok = file_part(VIEW + part[k][0], part[k][1], so_far) == 1;
    MEM32(0xC1410954) = 1;                               /* the directory entry gets this time */
    MEM32(0xC1410958) = seconds;
    ok &= close_photo(1) == 1;
    MEM32(0xC1409410)++;
    MEM32(0xC1410954) = 0;
    FREE_KB = free_kb(1);
    pictures_left();
    number_used();
    if (lock)
        sem_give(lock, 1);
    card_look();
    return ok;
}

static s32 fitting(u32 from, u32 to, u32 w, u32 h, u32 quality, u32 room)   /* a JPEG picture, less and less fine until it fits; its length, 0 or less = none */
{
    s32 n;
    while ((n = hw_jpeg(from, to, w, h, quality, 0, room)) <= 0 && quality > 40)
        quality -= 15;
    return n;
}

static u32 finish(u32 head)                              /* the canvas becomes a file; head = beginning of the last photo that could be read */
{
    u32 part[3][2], t = VIEW + head, k, p, q;
    s32 n, small, th;
    if (scale(CANVAS, CW, CH, 0, 0, CW, CH, PREV, 1616, 0, 1616, 1080))
        return 0;
    bar(THUMB, 160, 120, 0, 160, BLACK);
    if (scale(PREV, 1616, 1080, 0, 0, 1616, 1080, THUMB + 7 * 320, 160, 0, 160, 106))
        return 0;
    n = fitting(CANVAS, PIC, CW, CH, 90, END - PIC - 0x1000);
    small = fitting(PREV, FILEBUF, 1616, 1080, 80, 0x70000);
    if (n <= 0 || small <= 0)
        return 0;
    if ((p = field(t, 8, 0x8769))) {                     /* size in the EXIF data */
        k = word(p);
        if ((p = field(t, k, 0xA002)))
            put_word(p, CW);
        if ((p = field(t, k, 0xA003)))
            put_word(p, CH);
    }
    if ((p = field(t, 8, 0x0112)))                       /* orientation: as it lies */
        MEM8(p) = 1;
    k = word(field(t, 8, 0));                            /* the thumbnail */
    if ((p = field(t, k, 0x201)) && (q = field(t, k, 0x202)) && (k = word(p) + 12) < 0x6000) {
        th = fitting(THUMB, FILEBUF + 0x70000, 160, 120, 80, 0x6808 - k);
        if (th > 0 && (u32)th <= 0x6808 - k) {
            put_word(q, (u32)th);
            while (th--)
                MEM8(t + k + (u32)th) = MEM8(VIEW + FILEBUF + 0x70000 + (u32)th);
        }
    }
    part[0][0] = head, part[0][1] = HEAD;
    part[1][0] = PIC + 2, part[1][1] = (u32)n - 2;
    part[2][0] = FILEBUF, part[2][1] = (u32)small;
    k = HEAD + (u32)n - 2;                               /* where the small picture begins */
    put_word(t + 0x6846, k), put_word(t + 0x6856, (u32)small), put_word(t + 0x685A, k - MPF);
    return store_file(clock_now(), (const u32 (*)[2])part, 3);
}

/* The kernel hands out the room for the photos' JPEG and DNG data in blocks of the photos' work area.  In front of every block stand the words that
 * chain them, and after a photo with RAW some of these lie in our canvas.  The next press walks along the chain to give the blocks back (19803C) and would
 * never come to an end.  So photo_work_end() gives them back before the sheet, as the official program does before playback; the next photo makes the
 * chain anew.  Should there be such words all the same, they are put aside while the sheet is made: no photo can come in between, the worker task that
 * takes them is busy here. */
#define NCHAIN 16u
static struct { u32 at, word[6]; } chain[NCHAIN];        /* chain: next, previous | 1 = in use; a free block: 3 links, size */
static u32 chains;

static u32 aside(u32 n, u32 at)
{
    u32 k, p = at & 0x1FFFFFFF;
    if (p + sizeof chain[0].word <= RES || p >= END)
        return n;
    if (n < NCHAIN)
        for (chain[n].at = at, k = 0; k < 6; k++)
            chain[n].word[k] = MEM32(at + 4 * k);
    return n + 1;
}

static u32 chains_aside(void)                            /* 1 = all of them are safe */
{
    u32 id, t, a, k, n = 0, sound = 1;
    dis_dsp();
    for (id = 1; id <= 50 && sound; id++) {              /* the kernel's table: +8 it exists, +14 length, +18 and +28 first and last word pair of the chain, +30 begin */
        t = 0xC15CFE20u + 0x34 * id;
        a = MEM32(t + 0x30);
        if (!MEM32(t + 8) || (a & 0x1FFFFFFF) >= END || (a & 0x1FFFFFFF) + MEM32(t + 0x14) <= RES)
            continue;
        n = aside(n, a - 8);
        for (k = 0, a = MEM32(t + 0x18); a != t + 0x28 && sound; a = MEM32(a), k++) {
            sound = k < 200 && !(a & 3) && ((a >= 0x40000000 && a < 0x60000000) || (a >= 0xC0000000 && a < 0xE0000000));
            if (!sound)
                break;
            n = aside(n, a);
        }
    }
    ena_dsp();
    chains = n;
    return sound && n <= NCHAIN;
}

static void chains_back(void)
{
    u32 n, k;
    for (n = 0; n < chains; n++)
        for (k = 0; k < 6; k++)
            MEM32(chain[n].at + 4 * k) = chain[n].word[k];
    chains = 0;
}

static u32 sheet_make(u32 n, u32 size)                   /* returns the new state */
{
    u32 k, head = HEADS, spare = HEADS + 0x8000, found = 0;
    cols = 0;
    bar(CANVAS, CW, CH, 0, CW, BLACK);
    for (k = 0; k < n; k++) {
        if (sheet.stop)                                  /* the user wants to do something else */
            return 0;
        if (photo(k, spare, size))
            found = head, head = spare, spare = found, found = 1;
        else
            sheet.bad++;
        sheet.done = k + 1;
    }
    return sheet.stop ? 0 : found && finish(head) ? 2 : 3;
}

static void sheet_job(u32 *unused)
{
    u32 k, n = roll_taken(), size = roll_size(), s = 3;
    (void)unused;
    for (k = 0; k < 1500 && !(photos_rest() && written == sent && recorder_rests()) && !sheet.stop; k++)      /* with effects a photo needs some seconds */
        dly_tsk(10);
    if (sheet.stop)
        s = 0;
    else if (k < 1500 && n && n <= 72 && card_state() == 1 && MEM32(CARD_READY) == 1 && FREE_KB >= SHEET_KB) {
        photo_work_end();
        if (chains_aside()) {
            have = 0;                                    /* the canvas is needed */
            sheet.n = n;
            s = sheet_make(n, size);
            chains_back();
        }
    }
    sheet.state = s;
}

void sheet_start(void)                                   /* user interface task */
{
    u32 d = 0;
    sheet.done = sheet.bad = sheet.stop = 0;
    sheet.n = roll_taken();
    sheet.state = 1;
    file_job(sheet_job, &d, 4);
}
