/* Microphone recorder that runs beside the live view.  See snd.c. */
#ifndef SND_H
#define SND_H
#include "mod.h"
#ifndef SNDMEM
#define SNDMEM 0x01600000u                               /* 769536 bytes: 512 free, 1 s stereo, 512 free, 6 s mono; see tools/build_module.py */
#endif
#define DMA (SNDMEM + 0x200u)
#define DMASZ 192000u                                    /* 1 s, 48000 Hz, 16 bit, 2 channels: what the hardware writes, round and round */
#define MONO (DMA + DMASZ + 0x200u)
#define NMONO 288000u                                    /* samples: 6 s */
#define SNDEND (MONO + NMONO * 2)
#define PER_MS 48u

struct snd {
    u32 phase;                                           /* 0 off, 1 registers set, 2 started, 3 running, 9 never again */
    u32 rd;                                              /* next byte of the DMA ring to be copied */
    u32 total;                                           /* samples in the mono ring since it was started, silence included */
    u32 tref, sref;                                      /* at the time tref the microphone was at sample sref */
    u32 toff;                                            /* time of the last stop */
    u32 pos;                                             /* where the hardware was when it was stopped */
    u32 begun, starts, yields, taken, lost, late, wild, caller;
    s32 lmin, lmax, rmin, rmax;
    u32 t0, first;                                       /* time of the first start, first position seen */
    u32 away;                                            /* a burst has its shutter sound in the block */
    u32 still, deaths;                                   /* looks without a new sample, recordings that somebody stopped unasked */
    u32 stuck, loops;                                    /* the hardware went on saying "busy" after our stop; longest wait for it */
    u32 halted, rest, proven;                            /* 1, 2 = looks after our stop still to come; position then; the stop works */
    u32 hold;                                            /* sample + 1 that must not be overwritten before snd_release(), 0 = none */
};
#define S ((volatile struct snd *)(VIEW + SNDVAR))

void snd_reset(void);                                    /* once, before anything else */
void snd_burst(u32 what);                                /* before 16448(what) */
void snd_next_shot(void);
void snd_burst_over(void);
void snd_step(u32 want);                                 /* every 10 ms from one task: want = 1 while the live view is being recorded */
u32 snd_range(u32 from, u32 to, u32 *part, u32 *start);  /* sound between two times (now_ms) -> bytes; part = {offset, bytes, offset, bytes} */
void snd_hold(u32 from);                                 /* keep everything from this time on until snd_release() */
void snd_release(void);
void snd_report(u32 *x);                                 /* 14 numbers for the index */
u32 sound_aside(void);                                   /* clip.c: the ring is full: can the oldest sound that is still needed go elsewhere? 1 = done, there is another hold */
#endif
