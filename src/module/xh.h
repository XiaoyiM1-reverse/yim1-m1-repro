/* The functions like those of the FUJIFILM X half: what roll.c (film roll), pages.c (screens), half.c (3:4), two.c (2 in 1, contact sheet)
 * and filter.c (film effects) share. */
#ifndef XH_H
#define XH_H
#include "mod.h"

#ifndef HAVE_TWO
#define HAVE_TWO 1                                       /* 1 = 2 in 1 and contact sheet are in this build */
#endif

/* Words of the official settings store that the official program does not use (as 5A, 5B, 5C): kept in the flash with all other settings. */
#define ROLL MEM32(0xC1411090)                           /* property 5D: 'R' | size << 16 | taken << 8 | film << 6 | options | state; after the end: the last roll */
#define ROLL_FIRST MEM32(0xC1411098)                     /* property 5F: seconds of the start, also the name of the roll's list on the card */
#define ROLL_LAST MEM32(0xC14110A0)                      /* property 61: folder << 16 | number of the photo that stands last in the list */
#define SETUP MEM32(0xC141107C)                          /* property 58: 'X' | what was chosen last on our pages */
#define ITEM_ROLL 0x82000020u                            /* 52AAD4[..], for store_item() */
#define ITEM_FIRST 0x83000003u
#define ITEM_LAST 0x83000005u
#define ITEM_SETUP 0x8200001Bu

enum { OFF, READY, EXPOSED, FULL };                      /* state of a roll; EXPOSED: the film has to be wound on first */
#define R_DATE 4u
#define R_FINDER 8u
#define R_UPRIGHT 16u
/* setup word: film 0..1, size 2..3, the three options 4..6, 2 in 1: on 8, line 9..10 (0 none, 1 white, 2 black), right half first 11,
 * effects: grain 12..13 (0 none, 1 weak, 2 strong), light leak 14..15 (0 never, 1 now and then, 2 always), halation 16, expired film 17, dark corners 18 */
#define S_DATE 0x10u
#define S_FINDER 0x20u
#define S_UPRIGHT 0x40u
#define S_TWO 0x100u
#define S_LINE 9
#define S_RIGHT 0x800u
#define S_GRAIN 12
#define S_LEAK 14
#define S_HALO 0x10000u
#define S_OLD 0x20000u
#define S_CORNERS 0x40000u
#define S_FX 0x7F000u
#define S_FRESH (('X' << 24) | 1 | S_FINDER | 1 << S_LINE)
static inline u32 setup(void) { u32 v = SETUP; return v >> 24 == 'X' ? v : S_FRESH; }

static inline u32 roll_state(void) { return ROLL & 3; }
static inline u32 roll_size(void) { return ROLL >> 16 & 255; }
static inline u32 roll_taken(void) { return ROLL >> 8 & 255; }
static inline u32 roll_film(void) { return ROLL >> 6 & 3; }
static inline u32 roll_known(void) { return ROLL >> 24 == 'R' && roll_taken(); }           /* a running or a past roll with photos */

#define CTX 0xC09BBF58u
#define PAGE_ROLL 0x4000u                                /* our pages: choose; roll finished */
#define PAGE_DONE 0x4001u
#define RAW_ONLY (MEM8(0xC1401190) == 1)                 /* file format: 0 JPEG, 1 RAW, 2 RAW + JPEG */
#define ASPECT MEM8(0xC14011CC)                          /* 0 = 4:3, 1 = 3:2, 2 = 16:9, 3 = 1:1 */
#define TOO_LARGE (MEM8(0xC140113D) == 0x10)             /* 50 megapixels, enlarged by the camera */
#define PICTURES_LEFT MEM32(0xC1424AFC)
#define PROP_DRIVE 0x64u                                 /* 1 = continuous */
#define PROP_LAPSE 0x15u                                 /* 1 = time lapse */
#define PROP_SPEED 0x13u                                 /* shutter speed, 4D = TIME: the second press ends the exposure */
#define PROP_AEB 0x6Au                                   /* bracketing of exposure and of white balance, 0 = off */
#define PROP_WBB 0x6Bu
#define SHOOTING (!MEM8(0xC09B7EE8))                     /* the photo page has asked for a photo and waits for its end (12E580, 317420) */
#define PROP_REVIEW 0x6Eu
#define PROP_COLOUR 0x69u
extern u32 get_prop(u32 prop), slot_now(void);
extern void apply_prop(u32 prop);
extern s32 file_seek(u32 *h, u32 from, u32 *result);     /* 3155B8: h[1], h[2] = offset; the next read starts there */

/* roll.c */
enum { FINE, NO_CARD, NO_MODE, NO_JPG, NO_DRIVE, NO_WIFI, NO_43, NO_ROOM, NO_REST, NO_LARGE, NO_HDR, NO_LAPSE, NO_BRACKET, NO_MEMORY };
u32 roll_refused(void);                                  /* why a roll cannot begin now; FINE = it can */
u32 roll_trouble(void);                                  /* why the shutter does not work in a roll, apart from winding on */
u32 roll_begin(void);                                    /* FINE = begun */
void roll_end(void);
void roll_wind(void);
void roll_exposed(void), roll_closed(u32 ok, u32 jpg), roll_quiet(void), roll_catch_up(void);
void roll_flush(void);                                   /* save task, before it ends: the worker task waits for it */
void roll_tick(u32 restarted);                           /* main loop */
u32 roll_owed(void);                                     /* photos whose file is not on the card yet */
u32 roll_line(u32 n, char *path);                        /* worker task: path of the n-th photo of the list, then a 0 and the two digits of its number on the roll (30 bytes); 0 = none */
void setup_change(u32 clear, u32 set);                   /* user interface task */
u32 div32(u32 a, u32 b);

/* clip.c */
u32 photos_rest(void);                                   /* no photo is on its way from the sensor to the card */
u32 recorder_rests(void);                                /* while sheet.state is 1 the recorder takes no new picture; 1 = the last one is done */
void shot_forget(void);                                  /* switched on again */
void encoder_calm(u32 on);                               /* photo encoder: from now on it only calculates, the JPEG hardware is free / it needs it again */

/* half.c: photos are cut to the 3:4 part in the middle */
static inline u32 crop_on(void) { return roll_on() && ROLL & R_UPRIGHT && ASPECT == 0; }
void half_enc(u32 rec);                                  /* photo encoder's task, before the JPEG file is made */

/* two.c */
u32 two_fits(void);                                      /* room on the card for a pair and the file made of it */
u32 two_possible(void), two_shown(void);                 /* what the photo screen says: 0 nothing, 1 / 2 which photo comes next, 3 being joined */
void two_before(void), two_after(void);                  /* worker task, around a press */
u32 two_exposed(void);                                   /* WITH_PAIR or 0 */
void two_take(u32 rec), two_room(void), two_send(void);  /* photo encoder's task */
void two_written(u32 *unused);                           /* save task */
void two_fresh(void), two_tick(void);                    /* user interface task; main task */
struct sheet { volatile u32 state, done, n, bad, stop; };/* contact sheet: 0 nothing, 1 at work, 2 on the card, 3 failed; stop: end it for a photo */
extern struct sheet sheet;
#define SHEET_KB 0x6000u                                 /* free space that a contact sheet asks for: 24 MB */
void sheet_start(void);

/* stamp.c: what was wanted at the exposure of a photo; info = its exposure data (record + A50) */
#define WITH_DATE 1u
#define WITH_CROP 2u
#define WITH_PAIR 4u                                     /* bits 8..14: the effects, as in the setup word from bit 12 on */
u32 stamp_wanted(u32 info);

/* filter.c */
u32 fx_exposed(void);                                    /* an exposure begins; bits 8..14 of what to remember */
void fx_record(u32 rec);                                 /* photo encoder's task, before everything else */
u32 fx_refused(void);                                    /* why the next photo cannot get any: FINE, NO_MODE, NO_JPG, NO_DRIVE, NO_LARGE */
u32 fx_robbed(void);                                     /* somebody else uses the memory of the effects */
u32 fx_shown(void);                                      /* 1 = the next photo gets effects */
void fx_watch(void), fx_forget(void), fx_report(u32 *to);

/* pages.c */
void pages_tick(void);                                   /* main loop of the camera's main task */
void pages_install(void);                                /* worker task, once */

/* dump.c */
#define DUMP_KB 0x20000u                                 /* 128 MB free space required */
enum { DUMP_IDLE, DUMP_BUSY, DUMP_DONE, DUMP_FAIL, DUMP_STOPPED };
enum { DUMP_FINE, DUMP_NOCARD, DUMP_NOMODE, DUMP_NOWIFI, DUMP_NOBAT, DUMP_NOREST, DUMP_NOROOM };
struct dump { volatile u32 state, done, total, ok, bad, sec_done, sec_total, stop, kick; };
extern struct dump dump;
u32 dump_refused(void);
void dump_start(void);
void dump_step(u32 *unused);
void dump_tick(u32 restarted);
#endif
