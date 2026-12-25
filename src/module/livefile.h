/* Live Photo files: a QuickTime movie built in memory, and the matching mark for the JPEG. */
#ifndef LIVEFILE_H
#define LIVEFILE_H
#include "h264i.h"

#define LIVE_MAX_FRAMES 192
#define LIVE_NOTE 69            /* size of the Apple maker note */

typedef struct {
    u8 *buf, *end;              /* the file in memory */
    u8 *p;                      /* next free byte */
    s32 w, h, qp;
    s32 n;                      /* pictures so far */
    u32 size[LIVE_MAX_FRAMES];
    u32 at[LIVE_MAX_FRAMES];    /* moment at which the picture appears, 1/600 s from the start of the film */
    u32 snd, frames, rate, ch;  /* sound: place in the file, number of samples per channel, samples per second, channels */
} live_mov;

/* id: 36 characters */
void live_open(live_mov *m, u8 *buf, u32 cap, s32 w, s32 h, s32 qp);
/* the first picture appears at 0; 0 = no room */
s32 live_add(live_mov *m, h264_enc *e, const h264_pic *pic, u32 at);
/* optional, behind the last picture: 16 bit little endian sound that begins with the first picture; 0 = no room */
s32 live_sound(live_mov *m, const u8 *pcm, u32 frames, u32 rate, u32 ch);
/* until: length of the film, cover: moment of the photo, both in 1/600 s; returns the file size, 0 = no room */
u32 live_close(live_mov *m, u32 until, u32 cover, const char *id);
void live_note(u8 *note, const char *id);
/* where the maker note lies in a JPEG of the camera: file offset, 0 if there is none with room for ours */
u32 live_note_at(const u8 *jpeg, u32 have);
/* text form of an identifier made of four numbers */
void live_id(char *id, u32 a, u32 b, u32 c, u32 d);
#endif
