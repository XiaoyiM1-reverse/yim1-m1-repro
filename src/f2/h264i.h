/* Small H.264 encoder for the YI M1: intra pictures only, constrained baseline, CAVLC. */
#ifndef H264I_H
#define H264I_H
typedef unsigned char u8;
typedef unsigned short u16;
typedef signed short s16;
typedef unsigned int u32;
typedef signed int s32;

typedef struct {
    const u8 *y;                /* first luma sample */
    const u8 *c;                /* first chroma sample; Cb and Cr alternate */
    s32 ystep, ystride;         /* distance between luma samples in a line, between lines */
    s32 cstep, cstride;         /* distance between Cb samples in a line, between chroma lines */
    s32 cr;                     /* distance from a Cb to its Cr sample */
    s32 c422;                   /* 1: a chroma line for every luma line (two are averaged) */
} h264_pic;

typedef struct {
    u8 *p, *end;                /* output position, end of the buffer */
    u32 acc;                    /* bits not yet written, left aligned */
    s32 free;                   /* number of free bits in acc */
    s32 zeros;                  /* zero bytes in a row, for emulation prevention */
    s32 qp, qpc, w, h;          /* quantiser, size in macroblocks */
    const u8 *ylut;             /* optional tables applied to the samples (256 bytes each) */
    const u8 *clut;
    u8 nleft[8];                /* coefficient counts of the macroblock to the left: 4 luma, 2 Cb, 2 Cr */
    u8 right[32];               /* its reconstructed right edge: 16 luma, 8 Cb, 8 Cr */
    u8 mb[384];                 /* current macroblock: 256 luma, 64 Cb, 64 Cr */
    s16 co[384];
} h264_enc;

/* parameter sets without length or start code; return the number of bytes */
u32 h264_sps(u8 *out, s32 w, s32 h);
u32 h264_pps(u8 *out, s32 qp);
/* one picture as a sequence of NAL units, each behind its 4 byte length; returns the end, 0 if the buffer is too small */
u8 *h264_frame(h264_enc *e, const h264_pic *pic, u8 *out, u8 *end, s32 w, s32 h, s32 qp, u32 number);
#endif
