/* The Live Photo code for the web page: same encoder and movie builder as in the camera, compiled to WebAssembly.
 * The page draws each stored frame on a canvas and hands the RGBA pixels over. */
#include "livefile.h"
#define X(n) __attribute__((export_name(#n)))
#define MAXW 1024
#define MAXH 768
static u8 rgba[MAXW * MAXH * 4], luma[MAXW * MAXH], chroma[MAXW * MAXH], out[28 << 20], note[LIVE_NOTE], pcm[48000 * 2 * 2 * 5];
static char ident[40];
static live_mov mov;
static h264_enc enc;

X(px) u8 *px(void) { return rgba; }
X(id) char *id(u32 a, u32 b, u32 c, u32 d) { live_id(ident, a, b, c, d); return ident; }
X(apple) u8 *apple(void) { live_note(note, ident); return note; }
X(open) void open_(s32 w, s32 h, s32 qp) { live_open(&mov, out, sizeof out, w, h, qp); }

X(add) s32 add(u32 at)
{
    s32 w = mov.w, h = mov.h, x, y, i = 0;
    h264_pic p = {luma, chroma, 1, w, 2, w, 1, 1};
    const u8 *s = rgba;
    if (w > MAXW || h > MAXH || (w & 1))
        return 0;
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x += 2, i += 2, s += 8) {     /* BT.601, video range */
            s32 r = s[0], g = s[1], b = s[2], r2 = s[4], g2 = s[5], b2 = s[6];
            luma[i] = (u8)((16829 * r + 33039 * g + 6416 * b + 1081344) >> 16);
            luma[i + 1] = (u8)((16829 * r2 + 33039 * g2 + 6416 * b2 + 1081344) >> 16);
            r += r2; g += g2; b += b2;
            chroma[i] = (u8)((-9714 * r - 19070 * g + 28784 * b + 16842752) >> 17);
            chroma[i + 1] = (u8)((28784 * r - 24103 * g - 4681 * b + 16842752) >> 17);
        }
    return live_add(&mov, &enc, &p, at);
}

X(pcm) u8 *pcm_(void) { return pcm; }
X(sound) s32 sound(u32 frames, u32 rate, u32 ch) { return frames * ch * 2 <= sizeof pcm ? live_sound(&mov, pcm, frames, rate, ch) : 0; }
X(close) u32 close_(u32 until, u32 cover) { return live_close(&mov, until, cover, ident); }
X(file) u8 *file(void) { return out; }
X(noteat) u32 noteat(u32 have) { return live_note_at(out, have); }        /* header of the photo copied to file() */
