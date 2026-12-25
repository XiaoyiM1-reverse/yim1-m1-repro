/* Start of the module, called once by the loader of 3.2-f2 in the camera's worker task: change some words of the program in
 * memory so that they lead here.  Nothing is written to the flash; without battery everything is as before.
 *
 * The official program was compiled as a whole: a function may rely on registers r1-r3, r12 that the function it has called is
 * known to leave alone.  So every hook hands back all registers the way the official function has left them. */
#include "xh.h"

#define SAVE "push {r0-r3, r12, lr}\n"
#define BACK "pop {r0-r3, r12, lr}\n"
#define F(name) ".global " #name "\n" #name ": "

__asm__(".section .text.entry, \"ax\"\n"
        /* the loader calls the cached writable view; forget what the cache knows of the low view, go on there: official
         * functions are in reach of a branch from the low view only */
        F(entry) "push {r4, lr}\n ldr r0, =plus_low\n ldr r1, =plus_end - 1\n ldr r3, =dcache_drop\n mov lr, pc\n bx r3\n"
                 "pop {r4, lr}\n ldr r0, =begin\n bx r0\n .ltorg\n"
        ".text\n"
        F(half_v) SAVE "bl half_press\n" BACK "b half_job\n"
        /* 7D668, worker task: bl photo_job */
        F(shot_v) SAVE "bl before_shot\n" BACK "push {lr}\n bl photo_job\n" SAVE "bl after_shot\n" BACK "pop {pc}\n"
        /* 11DA14, first word of the function that takes a record */
        F(exposure_v) SAVE "bl exposure\n" BACK "push {r1, r4, lr}\n b record_2\n"
        /* 121958, photo encoder: bl rcv_msg */
        F(encoder_v) "push {lr}\n bl rcv_msg\n" SAVE "bl photo_encoder\n" BACK "pop {pc}\n"
        /* 121C08, photo encoder, the photo's message to the save task has gone: bl 11BE48; r1 = message */
        F(sent_v) SAVE "bl two_send\n" BACK "b enc_said\n"
        /* 121EB4, save task: bl close_photo; r7 = list of the file's parts: kind, address of the first; r11 = length; r10 bit 28: a fault */
        F(closed_v) "push {lr}\n bl close_photo\n" SAVE "ldr r1, [r7, #4]\n mov r2, r11\n ldr r3, [r7]\n and r3, r3, #255\n and r12, r10, #0x10000000\n"
        "orr r3, r3, r12\n bl file_closed\n" BACK "pop {pc}\n"
        /* 121D58, save task, wait for a message: r3 = address of the box number, r2 = time limit, message goes to [sp] */
        F(next_v) "ldr r0, [r3]\n mov r1, sp\n push {r0-r2, lr}\n"
        "1: ldr r0, [sp, #8]\n bl next_limit\n mov r2, r0\n ldm sp, {r0, r1}\n bl rcv_msg\n" SAVE
        "ldr r1, [sp, #28]\n bl next_came\n cmp r0, #0\n" BACK "bne 1b\n add sp, sp, #12\n pop {pc}\n"
        /* 4015CC, first word of "is the sound unit busy": our recording ends first */
        F(wanted_v) SAVE "mov r0, lr\n bl snd_yield\n cmp r0, #0\n" BACK "movne r0, #0\n bxne lr\n push {r4, r5, lr}\n b unit_busy_2\n"
        /* 16448, first word of the function that sets up, plays or ends the shutter sound of a burst */
        F(burst_v) SAVE "bl snd_burst\n" BACK "push {r4, lr}\n b burst_sound_2\n"
        /* 12A324 and 12C9C4: bl top_bar in the two full redraws of the photo screen */
        F(bar_v) "push {lr}\n bl top_bar\n" SAVE "bl live_bar\n" BACK "pop {pc}\n"
        /* 262F8, main loop of the camera's main task, about every 100 ms while the live view is on: bl 33BA0 */
        F(tick_v) SAVE "bl gui_tick\n" BACK "b loop_next\n"
        /* 1320C0: bl photo_tap; r7 = message of the release */
        F(tap_v) SAVE "bl tapped\n cmp r0, #0\n" BACK "beq photo_tap\n mov r0, #0\n bx lr\n"
        /* FE904, last lines of the function that starts the live view: bl unlock */
        F(lvback_v) SAVE "bl live_view_back\n" BACK "b unlock\n"
        /* 10A304, first word of the last step of switching off, then the memory goes to sleep: the microphone must not write any more */
        F(off_v) SAVE "mov r0, lr\n bl snd_yield\n" BACK "push {r0, lr}\n b power_off_2\n"
        /* 14F5B0, web request: r4 = message, frame {r0, r4, r5, r6, pc} */
        F(web_v) "mov r0, r4\n bl request\n cmp r0, #0\n ldreq r0, [r4, #8]\n beq http_official\n pop {r0, r4, r5, r6, pc}\n");

extern void half_v(void), shot_v(void), exposure_v(void), encoder_v(void), closed_v(void), next_v(void), wanted_v(void), burst_v(void);
extern void sent_v(void), bar_v(void), tick_v(void), tap_v(void), web_v(void), lvback_v(void), off_v(void), step(void);
#ifdef HAVE_MTA
extern void usb_mode_v(void);
#endif

#define BL 0xEB000000u
#define B 0xEA000000u
/* the build script compares the second column with the flashed firmware */
const struct patch { u32 at, old, op; void (*to)(void); } patches[] = {
    {0x07D564, OLD_HALF, B, half_v},
    {0x07D668, OLD_SHOT, BL, shot_v},
    {0x11DA14, 0xE92D4012, B, exposure_v},
    {0x121958, 0xEB01E011, BL, encoder_v},
    {0x121C08, 0xEBFFE88E, BL, sent_v},
    {0x121EB4, OLD_CLOSE, BL, closed_v},
    {0x121D58, 0xEB08B5BB, BL, next_v},
    {0x4015CC, 0xE92D4030, B, wanted_v},
    {0x016448, 0xE92D4010, B, burst_v},
    {0x12A324, 0xEBFFFBF9, BL, bar_v},
    {0x12C9C4, 0xEBFFF251, BL, bar_v},
    {0x0262F8, 0xEB003628, BL, tick_v},
    {0x1320C0, 0xEBFFF96F, BL, tap_v},
    {0x0FE904, 0xEBFC1208, BL, lvback_v},
    {0x10A304, 0xE92D4001, B, off_v},
    {0x14F5B0, OLD_WEB, B, web_v},
    {F2_STEP, OLD_STEP, B, step},
#ifdef HAVE_MTA
    {0x0B4D14, 0xEB0924F3, BL, usb_mode_v},
#endif
};
#define N (sizeof patches / sizeof patches[0])

void install(void)
{
    volatile u32 *b;
    u32 k, at;
    for (k = 0; k < N; k++)
        if (MEM32(VIEW + patches[k].at) != patches[k].old)       /* another program, or done already */
            return;
    for (b = (volatile u32 *)BSS; b < (volatile u32 *)(BSS + BSS_SIZE); b++)
        *b = 0;
    dis_dsp();                                           /* nobody sees half of the changes */
    for (k = 0; k < N; k++) {
        at = patches[k].at;
        MEM32(VIEW + at) = patches[k].op | (((u32)patches[k].to - at - 8) >> 2 & 0xFFFFFF);
        dcache_drop(at, at + 3);
    }
    icache_flush();
    ena_dsp();
    if (live_on())
        start();
}

static u32 ours(void)                                    /* do all places of the table lead here? */
{
    u32 k, at;
    for (k = 0; k < N; k++) {
        at = patches[k].at;
        if (MEM32(VIEW + at) != (patches[k].op | (((u32)patches[k].to - at - 8) >> 2 & 0xFFFFFF)))
            return 0;
    }
    return 1;
}

extern const u32 plus_end[];                             /* end of the lower part, from the build script */
extern void look_install(void);                          /* look.c */
extern void stamp_install(void);                         /* stamp.c */

/* The upper part of the file lies behind the lower one, on the places of the variables and of the sound: to its own place with it, first of all. */
static void spread(void)
{
    const volatile u32 *from = (const volatile u32 *)(VIEW + (u32)plus_end);
    volatile u32 *to = (volatile u32 *)(VIEW + HIGH);
    u32 n;
    dcache_drop(0xC0000000u + HIGH, 0xC0000000u + HIGH + HIGH_SIZE - 1);
    for (n = HIGH_SIZE / 4; n; n--)
        *to++ = *from++;
}

extern const struct { u32 at, old, op, to; } half_patches[2];               /* half.c */
static void half_install(void)
{
    u32 k, at;
    for (k = 0; k < 2; k++)
        if (MEM32(VIEW + half_patches[k].at) != half_patches[k].old)
            return;
    for (k = 0; k < 2; k++) {                            /* no photo is on its way yet: the module comes at a half press */
        at = half_patches[k].at;
        MEM32(VIEW + at) = half_patches[k].op | ((half_patches[k].to - at - 8) >> 2 & 0xFFFFFF);
        dcache_drop(at, at + 3);
    }
    icache_flush();
}

void begin(void)                                         /* parts that do not need each other; the first one clears the variables */
{
    spread();
    install();
    if (!ours())                                         /* another program is in the flash than this file was made for: change nothing at all */
        return;
    roll_catch_up();                                     /* before the looks: a roll says which film it is */
    look_install();
    stamp_install();
    half_install();
    fx_watch();
    pages_install();
}
