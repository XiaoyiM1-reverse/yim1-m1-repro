/* Module for 3.2-f2 (file M1PLUS.BIN on the card): what its parts share.  Memory map: tools/build_module.py. */
#ifndef MOD_H
#define MOD_H
#include "m1fw.h"

#define VIEW 0x40000000u                                 /* the same memory, not cached */
#define TCB(id) (0xC15BC2B0u + 0x74u * (id))             /* the kernel's task table: entry address +14, state +23 (0 = no task) */
#define PAGE_NOW MEM32(0xC09BBF58 + 0x184)
#define PHOTO_PAGE 0xC09B8088u                           /* live view for photos */
#define MOVIE MEM8(0xC1401123)
#define SWITCH MEM32(0xC1411084)                         /* property 5A of the settings store; nothing official uses it */
#define LOFF 0x46464F4Cu                                 /* "LOFF" = Live Photo off; everything else, also 0 on a fresh camera = on */
#define DATE_WORD MEM32(0xC141108C)                      /* property 5C, not used by the official program either */
#define DATE_ON 0x45544144u                              /* "DATE" = print the date into photos; everything else = do not */

/* variables of 3.2-f2 (struct ring in src/f2/live.c): its task runs our recorder now */
#define F2(i) MEM32(0x415D8000u + 4 * (i))
#define F2_ID F2(13)
#define F2_PLUS F2(28)
#define OURS 0x33664C50u
extern void f2_task(void), f2_start(void);

/* kernel, files, save task */
extern s32 sem_take(u32 id, u32 n, s32 ms);
extern s32 sem_give(u32 id, u32 n);
extern void dis_dsp(void), ena_dsp(void);                /* no task switches */
extern u32 free_kb(u32 one);

#define HDR (MEM8(0xC140112D) == 0x31)                   /* scene: several exposures, one photo, made and written another way: no Live Photo */

/* screen */
extern void osd_begin(void), osd_end(void);
extern void osd_request(const u32 *what);                /* {function, argument, 0}: runs in the screen task */
extern u32 plane_word(u32 plane);                        /* address of the plane's pixels >> 2, 720 bytes a line */
extern s32 store_item(u32 save, u32 item), store_commit(void);

/* clip.c */
u32 alive(void);                                         /* our recorder's task exists since this switching on */
void start(void);                                        /* only in the worker task */
void start_soon(void);                                   /* from any task */
u32 photo_shown(void);                                   /* 1 = between an exposure and the return of the live view */
u32 clip_busy(void);                                     /* 1 = the live view is back after a photo and its clip is not on the card yet */

u32 roll_on(void);                                       /* roll.c: a film roll is in the camera */
/* a roll has no Live Photos: its files stay plain photos */
static inline u32 live_on(void) { return SWITCH != LOFF && !roll_on(); }
#endif
