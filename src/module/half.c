/* Photos cut to the upright 3:4 part in the middle, during a film roll that wants it (4:3 photos from the sensor only).
 *
 * Nothing is moved in memory: the JPEG hardware can encode a part of a larger picture (the official program does so for square thumbnails).
 *   1209C8  developer task   tst sl, #1      sizes in the photo's record, and the preview; the official code then makes thumbnail and quick view from it
 *   121AD4  encoder task     (stamp.c's hook, after the date) keeps the part and shows the driver the whole line
 *   F9C6C   encoder task     bl 2C94D0       writes the part into the size block of the main JPEG
 * The size 2912 x 3888 follows from the hardware: the width has to be a multiple of 16, or the camera's playback refuses the file. */
#include "xh.h"

extern s32 scaler(u32 *request);                         /* 2C9BD4: 43h words, 0 = ok */
#define R(o) MEM32(rec + (o))

static u32 hit, hit_rec, w0, h0, line, lines, x0, y0;    /* the part of the photo that is in the encoder now */

/* one pass of the scaler: part cw x ch at x, y of src -> ow x oh at column left of a picture with lines of dline pixels; 0 = ok */
s32 scale(u32 src, u32 sline, u32 slines, u32 x, u32 y, u32 cw, u32 ch, u32 dst, u32 dline, u32 left, u32 ow, u32 oh)
{
    u32 q[0x43], i;
    for (i = 0; i < 0x43; i++)
        ((volatile u32 *)q)[i] = 0;
    q[0] = (src & 0x1FFFFFFF) >> 2, q[1] = (dst & 0x1FFFFFFF) >> 2, q[2] = sline, q[3] = slines;
    q[4] = cw, q[5] = ch, q[6] = x, q[7] = y, q[8] = ow, q[9] = oh, q[10] = dline - left - ow, q[11] = left;
    return scaler(q) || q[12] ? -1 : 0;
}

/* a column of one colour; x, w even; a word = two pixels Cb, Y, Cr, Y */
void bar(u32 pic, u32 pline, u32 rows, u32 x, u32 w, u32 word)
{
    volatile u32 *p = (volatile u32 *)((pic & 0x1FFFFFFF) + VIEW) + (x >> 1);
    u32 i;
    for (; rows--; p += pline >> 1)
        for (i = 0; i < w >> 1; i++)
            p[i] = word;
}

static void desc(u32 d, u32 w, u32 h, u32 dline, u32 rows, u32 x, u32 y)
{
    MEM32(d + 8) = w, MEM32(d + 12) = h, MEM32(d + 16) = dline, MEM32(d + 20) = rows, MEM32(d + 24) = x, MEM32(d + 28) = y;
}

/* again = the official code would make the preview from the main picture now; 1 = done here */
u32 half_dev(u32 rec, u32 again)
{
    u32 w = R(0x228), h = R(0x22C), cw = (h * 3 >> 2) & ~15u, x = ((w - cw) >> 1) & ~1u, ph = R(0x14C);
    u32 pw = ((ph * 3 >> 2) + 8) & ~15u, main = R(0x1150), prev = R(0x1154), pline = R(0x150);
    if (!R(0x4C) || !R(0x118C) || !R(0xA50) || !(stamp_wanted(R(0xA50)) & WITH_CROP) || R(0x220) != 2 || R(0x230) != w || w * 3 != h * 4)
        return 0;                                        /* no JPEG, not from the sensor, not wanted, another aspect, done already */
    if (again ? scale(main, w, h, x, 0, cw, h, prev, pw, 0, pw, ph)                      /* RAW + JPEG: from the main picture */
              : scale(prev, pline, ph, ((pline - pw) >> 1) & ~1u, 0, pw, ph, prev, pw, 0, pw, ph))      /* the middle of the preview, packed in place */
        return 0;                                        /* nothing has been changed: an ordinary photo */
    desc(rec + 0x220, cw, h, w, h, x, 0);                /* main picture: 2912 x 3888 of 5184 x 3888 */
    desc(rec + 0x140, pw, ph, pw, ph, 0, 0);             /* preview 816 x 1080 */
    desc(rec + 0xD0, 360, 480, 720, 480, 180, 0);        /* quick view on the screen */
    bar(R(0x1158), 160, 120, 0, 36, 0x80008000);         /* thumbnail: always 160 x 120, black beside the picture */
    bar(R(0x1158), 160, 120, 124, 36, 0x80008000);
    desc(rec + 0x308, 88, 120, 160, 120, 36, 0);
    return 1;
}

void half_enc(u32 rec)                                   /* the main picture lies complete in memory, no JPEG yet */
{
    u32 b = rec + 0xBF0;
    hit = 0;
    if (MEM32(b + 4) != 2 || MEM32(b + 0x14) == MEM32(b + 0xC) || !MEM32(rec + 0xA50) || !(stamp_wanted(MEM32(rec + 0xA50)) & WITH_CROP))
        return;
    w0 = MEM32(b + 0xC), h0 = MEM32(b + 0x10), line = MEM32(b + 0x14), lines = MEM32(b + 0x18), x0 = MEM32(b + 0x1C), y0 = MEM32(b + 0x20);
    MEM32(b + 0xC) = line, MEM32(b + 0x10) = lines;      /* the driver and its search for the quality see the whole picture */
    hit_rec = rec;
    hit = 1;
}

void half_main(u32 z)                                    /* z = size block of the main JPEG */
{
    if (!hit)
        return;
    hit = 0;
    if (MEM32(z + 0xC) == line && MEM32(z + 0x10) == lines)
        MEM32(z + 0x14) = w0, MEM32(z + 0x18) = h0, MEM32(z + 0x1C) = x0, MEM32(z + 0x20) = y0;
    MEM32(hit_rec + 0xBFC) = w0, MEM32(hit_rec + 0xC00) = h0;
}

#define F(name) ".global " #name "\n" #name ": "
__asm__(".text\n"
        /* 1209C8: fp = record, bit 0 of sl = "the main picture was changed, make the preview again" (it would read it without the cut); the flags are the result */
        F(half_dev_v) "push {r0-r3, r12, lr}\n mov r0, r11\n and r1, r10, #1\n bl half_dev\n cmp r0, #0\n bicne r10, r10, #1\n tst r10, #1\n pop {r0-r3, r12, pc}\n"
        F(half_main_v) "push {r0-r3, r12, lr}\n mov r0, r2\n bl half_main\n pop {r0-r3, r12, lr}\n b main_jpeg\n");
extern void half_dev_v(void), half_main_v(void);
const struct { u32 at, old, op, to; } half_patches[] = {
    {0x1209C8, 0xE31A0001, 0xEB000000u, (u32)half_dev_v},
    {0x0F9C6C, 0xEB073E17, 0xEB000000u, (u32)half_main_v},
};
