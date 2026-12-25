/* Live Photo files: a QuickTime movie built in memory, and the matching mark for the JPEG. */
#ifndef LIVEFILE_H
#define LIVEFILE_H
#include "h264i.h"

#define LIVE_MAX_FRAMES 64
#define LIVE_NOTE 69            /* size of the Apple maker note */

typedef struct {
    u8 *buf, *end;              /* the file in memory */
    u8 *p;                      /* next free byte */
    s32 w, h, qp;
    s32 n;                      /* pictures so far */
    u32 size[LIVE_MAX_FRAMES];
} live_mov;

/* id: 36 characters */
void live_open(live_mov *m, u8 *buf, u32 cap, s32 w, s32 h, s32 qp);
s32 live_add(live_mov *m, h264_enc *e, const h264_pic *pic);            /* 0 = no room */
/* ticks: duration of a picture in 1/600 s; cover: number of the picture that belongs to the photo; returns the file size, 0 = no room */
u32 live_close(live_mov *m, u32 ticks, s32 cover, const char *id);
void live_note(u8 *note, const char *id);
/* where the maker note lies in a JPEG of the camera: file offset, 0 if there is none with room for ours */
u32 live_note_at(const u8 *jpeg, u32 have);
/* text form of an identifier made of four numbers */
void live_id(char *id, u32 a, u32 b, u32 c, u32 d);
#endif
