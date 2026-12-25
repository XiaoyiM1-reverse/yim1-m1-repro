/* More looks in the camera's own colour mode menu, added by the module at run time (nothing is flashed): buttons behind the five
 * official ones on page 1A00, in the free cells (470,172), (50,315), (260,315), (470,315).  Which looks there are, their numbers,
 * names and sample pictures stand in look_data.h, made from a list (tools: look_data.py); nothing here knows a single look.
 *
 * State: the official setting (property 69) stays at 0 = Standard, because a stored value above 4 makes the official page write to
 * address 4 when the module is not there.  Our own word, property 5B of the settings store, says which of our looks Standard means;
 * a word that no look has means Standard.  It is stored and loaded with the other settings.  Without the module (battery was out, no
 * card) the camera simply shows Standard.
 *
 * Way to the picture: the official converter turns the setting into the number of the imaging side; for our looks it gives 28..2F,
 * numbers that change nothing in the official program.  Matrix, gamma table, equaliser and luma curve are filled in where the
 * official set-up asks for them, for the live view and for every photo anew.
 *
 * look_install() runs once in the worker task.  It changes either all words of the table below or none. */
#include "xh.h"

struct look {
    struct { u8 l, c; signed char h; } node[24];         /* +0: 24 hues x (luma /128, chroma /128, turn x 32/65536) */
    u8 slope[17], unused[3];                             /* +72: luma curve, 17 slopes /128 */
    u32 black;                                           /* +92: first point of the curve /4096 */
    const u16 *chroma, *gamma;                           /* +96, +100: chroma matrix, own gamma tables; 0 = the official ones */
    u32 number, word;                                    /* +104: number of the imaging side; our word in the settings store */
    const u8 *zh, *zht, *en;                             /* names, UTF-16 high byte first */
    const u8 *jpeg;                                      /* sample picture 200x133 */
    u32 jpeg_size;
};
#include "look_data.h"

/* asked for by the licence of the film data; stays readable in the file */
const char film_credit[] = "Film looks Portra 400, UltraMax 400, Gold 200: derived from spektrafilm by Andrea Volpato, "
    "https://github.com/andreavolpato/spektrafilm, CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/ - modified: "
    "fitted to the colour blocks of the YI M1; contrast, colour strength, warmth and some hues set by hand.";
#define SAME(what) _Static_assert(what, "the assembler lines below count on it")
SAME(__builtin_offsetof(struct look, slope) == 72);
SAME(__builtin_offsetof(struct look, black) == 92);
SAME(__builtin_offsetof(struct look, chroma) == 96);
SAME(__builtin_offsetof(struct look, gamma) == 100);
_Static_assert(LOOKS >= 1 && LOOKS <= 4, "the page has four free cells");

#define LOOK_TAP 6u                                      /* our first button's number for the page and for the official setter, turned into 0 + word */
#define LOOK_ID 0x1F0u                                   /* text number of the first name, the camera has 0..359 */
#define LOOK_WORD MEM32(0xC1411088)                      /* property 5B: nothing official uses it */
#define LOOK_ITEM 0x8200001Eu                            /* 52AAD4[5B] */

#define COLOUR 0x69u
#define CURRENT(slot) MEM32(0xC1415EDCu + 4 * (8 * COLOUR + (slot)))
#define PAGE 0xC09C55E0u                                 /* page 1A00 */
#define BUTTON(i) MEM32(PAGE + 8 + 4 * (i))              /* by stored value; ours from 5 on */
#define BUTTONS MEM32(PAGE + 0x40C)
#define TOUCHED MEM32(0xC09C5A30)                        /* number of the button under the finger, 5 = none, ours from 6 on */
#define LANGUAGE ((volatile const char *)0x5DE4C833)     /* the letters behind "LANG=" of the text block in memory */
#define PICTURES ((volatile const struct picture *)0x6B9264)
#define LV_ON MEM8(0xC14C76D2)
#define SLOT MEM32(0xC09C3038)                           /* the user interface's idea of the mode dial */
#define WORDS 0x2Bu                                      /* length of a button object, 0xAC bytes; also in the assembler lines */

struct picture { u32 at, size; };

extern void converter(u32 prop, u32 slot), set_prop(u32 prop, u32 value), live_apply(u32 kind), button_draw(u32 button);
extern u32 show_pictures(const void *request);
extern s32 store_item(u32 save, u32 item);

static volatile u32 look_button[LOOKS][WORDS];

/* ------------------------------------------------------------------------------------------------------------- setting */
static u32 chosen(void)                                  /* 0..LOOKS-1, LOOKS = none of ours */
{
    u32 k, w = LOOK_WORD;
    for (k = 0; k < LOOKS && looks[k].word != w; k++)
        ;
    return k;
}

u32 look_number(u32 prop, u32 slot)                      /* slots 0..4 = Auto P A S M; movie, scenes and templates stay as they are.  0 = the official way */
{
    u32 k = prop != COLOUR || slot > 4 ? LOOKS : roll_on() ? roll_film() : !CURRENT(slot) ? chosen() : LOOKS;                 /* a roll has one film */
    return k < LOOKS ? looks[k].number : 0;
}

u32 look_set(u32 v)                                      /* whoever sets the colour mode: page, phone */
{
    u32 k = v - LOOK_TAP;
    LOOK_WORD = k < LOOKS ? looks[k].word : 0;
    return k < LOOKS ? 0 : v;
}

void look_job(void) { store_item(1, LOOK_ITEM); }        /* worker task, the official job writes the store right after this */
void look_reset(void)                                    /* all settings back to the start values; the job stores all words */
{
    LOOK_WORD = 0;
    DATE_WORD = 0;                                       /* nobody expects a date in the photos after that, nor effects or 2 in 1 */
    SETUP = 0;
    SWITCH = 0;                                          /* Live Photo as on a new camera: on */
}

/* ---------------------------------------------------------------------------------------------------------------- page */
u32 look_value(u32 v)                                    /* which button is the chosen one; the official page would write to address 4 for v > 5 */
{
    u32 k = !v && SLOT < 5 ? chosen() : LOOKS;
    return k < LOOKS ? 5 + k : v > 4 ? 0 : v;
}

void look_page(void)                                     /* our buttons = the fifth one at other places with other texts */
{
    volatile const u32 *a = (volatile const u32 *)BUTTON(4);
    u32 i, k, x, y;
    if (!a || BUTTONS != 5)
        return;
    for (k = 0; k < LOOKS; k++) {
        volatile u32 *b = look_button[k];
        for (i = 0; i < WORDS; i++)
            b[i] = a[i];
        x = k ? 50 + 210 * (k - 1) : 470;
        y = k ? 315 : 172;
        b[1] = 0;                                        /* not chosen */
        b[0x2C / 4] = x;
        b[0x30 / 4] = y;
        b[0x5C / 4] = LOOK_ID + k;
        b[0x68 / 4] = (x + 10) | (y + 0x72) << 16;       /* place of the text */
        b[0x78 / 4] = LOOK_ID + k;                       /* second text object, not shown */
        BUTTON(5 + k) = (u32)b;
    }
    BUTTONS = 5 + LOOKS;
}

void look_draw(void)
{
    u32 k;
    for (k = 0; k < LOOKS; k++)
        button_draw((u32)look_button[k]);
}

void look_tap(const u32 *event)
{
    u32 v = TOUCHED;
    if (event[2] != 0x400D1 && event[2] != 0x400D2)
        return;
    set_prop(COLOUR, v);
    apply_prop(COLOUR);
}

/* The official function 15FDC0 has room for the pictures 0..15 of its table and for nine cells; five pictures = this page.  This
 * does the same with ours behind the official ones and leaves by the same call. */
u32 look_thumbs(const u32 *what, u32 arg)
{
    struct picture p[9];
    struct { u32 done; u16 grid, unused; const struct picture *list; u32 at, to, step, arg; } q;
    u32 k;
    for (k = 0; k < 9; k++) {
        p[k].at = k < 5 ? PICTURES[((const u32 *)what[0])[k]].at : k - 5 < LOOKS ? (u32)looks[k - 5].jpeg : 0;
        p[k].size = k < 5 ? PICTURES[((const u32 *)what[0])[k]].size : k - 5 < LOOKS ? looks[k - 5].jpeg_size : 0;
    }
    q.done = 0x15FDAC;
    q.grid = 0x0303;                                     /* 3 x 3 cells */
    q.unused = 0;
    q.list = p;
    q.at = 0x001D0032;                                   /* (50, 29) */
    q.to = 0x00A200FA;                                   /* (250, 162) */
    q.step = 0x008F00D2;                                 /* 210, 143 */
    q.arg = arg;
    return show_pictures(&q);
}

const u8 *look_text(u32 id)
{
    const struct look *l = &looks[id - LOOK_ID];
    return LANGUAGE[0] != 'C' || LANGUAGE[1] != 'H' ? l->en : LANGUAGE[2] == 'T' ? l->zht : l->zh;
}

/* -------------------------------------------------------------------------------------------------------------- places */
#define SAVE "push {r0-r3, r12, lr}\n"
#define BACK "pop {r0-r3, r12, lr}\n"
#define F(name) ".global " #name "\n" #name ": "
#define STR2(x) #x
#define STR(x) STR2(x)
#define NUMBER "ldr r0, [r2, #0x44]\n"
__asm__(".text\n"
        /* Picture, three places inside the set-up function 3D7FA0 (live view, photo, movie).  NOTHING HERE MAY TOUCH THE STACK: the
         * official function fills register 3011801C from words below its stack pointer that an earlier call has left there.
         * A number without a look goes the official way with the registers the official function gets.
         * 3E6668, equaliser: bl film_lookup, r0 = mode, r7 = parameters; r0-r6, r9, r12, lr are free up to film_end.
         * r7 + 9C: hue, luma, chroma, new hue of 16 nodes, 16 words each; r7 + 1F8: the same of 8 nodes; r7 + 278: curve on, r7 + 27C: its
         * 16 points, r7 + 2BC: its 17 slopes.  r9 = the look */
        F(look_film_v) "cmp r0, #0x28\n blo film_lookup\n cmp r0, #0x2F\n bhi film_lookup\n"
        " ldr r12, =look_by_number - 0xA0\n ldr r12, [r12, r0, lsl #2]\n cmp r12, #0\n beq film_lookup\n"
        " mov lr, r12\n mov r0, r12\n add r1, r7, #0x9C\n mov r2, #16\n"
        "1: mov r3, r2\n"
        "2: ldrb r4, [r0], #1\n ldrb r5, [r0], #1\n ldrsb r6, [r0], #1\n ldr r9, [r1]\n"
        " mov r4, r4, lsl #2\n mov r5, r5, lsl #5\n add r6, r9, r6, lsl #5\n"
        " str r4, [r1, r2, lsl #2]\n str r5, [r1, r2, lsl #3]\n add r12, r1, r2, lsl #3\n str r6, [r12, r2, lsl #2]\n"
        " add r1, r1, #4\n subs r3, r3, #1\n bne 2b\n"
        " cmp r2, #16\n moveq r2, #8\n addeq r1, r7, #0x1F8\n beq 1b\n"
        " mov r1, #1\n str r1, [r7, #0x278]\n add r1, r7, #0x27C\n ldr r2, [lr, #92]\n mov r3, #0\n"        /* r0 stands at the slopes */
        "3: ldrb r4, [r0, r3]\n str r4, [r1, #0x40]\n cmp r3, #16\n beq film_end\n"
        " str r2, [r1], #4\n add r3, r3, #1\n ldrb r5, [r0, r3]\n add r2, r2, r4\n add r2, r2, r5\n b 3b\n .ltorg\n"
        /* 3E5C18, first word of the matrix function: r1 = matrix A, behind it matrix B, eleven bits each, r2 = picture's data; r0-r3 free */
        F(look_matrix_v) NUMBER " cmp r0, #0x28\n blo matrix_2\n cmp r0, #0x2F\n bhi matrix_2\n"
        " ldr r3, =look_by_number - 0xA0\n ldr r3, [r3, r0, lsl #2]\n cmp r3, #0\n ldrne r3, [r3, #96]\n cmpne r3, #0\n beq matrix_2\n"
        " add r1, r1, #0x24\n mov r2, #9\n"
        "1: ldrh r0, [r3], #2\n str r0, [r1], #4\n subs r2, r2, #1\n bne 1b\n bx lr\n .ltorg\n"
        /* 3E6D9C, gamma loader: ldr r0, [r1, r4, lsl #2]; r1 = 877DC8 always, r4 = 0, or 1 when exposed one stop under; r5 = picture's data */
        F(look_gamma_v) "ldr r0, [r5, #0x44]\n cmp r0, #0x28\n blo 1f\n cmp r0, #0x2F\n bhi 1f\n"
        " ldr r1, =look_by_number - 0xA0\n ldr r0, [r1, r0, lsl #2]\n ldr r1, =0x877DC8\n cmp r0, #0\n ldrne r0, [r0, #100]\n cmpne r0, #0\n beq 1f\n"
        " orr r0, r0, #0xC0000000\n add r0, r0, r4, lsl #12\n bx lr\n"
        "1: ldr r0, [r1, r4, lsl #2]\n bx lr\n .ltorg\n"
        /* 41464, first word of the converter: r0 = property, r1 = slot; gives r0, r1, r2 like the official one */
        F(look_conv_v) SAVE "bl look_number\n cmp r0, #0\n strne r0, [sp, #8]\n" BACK "addeq r0, r1, r0, lsl #3\n beq converter_2\n"
        " ldr r1, =0x52A59A\n ldr r0, =0xC1401074\n str r2, [r0, #0x18]\n bx lr\n"
        /* 44AD0, setting job in the worker task: bl converter; the store is written behind it */
        F(look_job_v) SAVE "bl look_job\n" BACK "b converter\n"
        /* 43710, first word of the job that sets everything back */
        F(look_reset_v) SAVE "bl look_reset\n" BACK "push {r0, r1, r2, r4, r5, r6, r7, r10, lr}\n b reset_2\n"
        /* 15A80C, setter, case colour mode: mov r1, r4 */
        F(look_set_v) "push {r0, r2, r3, r12, lr}\n mov r0, r4\n bl look_set\n mov r4, r0\n mov r1, r0\n pop {r0, r2, r3, r12, pc}\n"
        /* 16936C, page constructor: bl page_body */
        F(look_page_v) "push {lr}\n bl page_body\n" SAVE "bl look_page\n" BACK "pop {pc}\n"
        /* 1693A0, 169410, 16946C: bl get_prop */
        F(look_value_v) "push {lr}\n bl get_prop\n push {r1-r3, r12}\n bl look_value\n pop {r1-r3, r12}\n pop {pc}\n"
        /* 1693E0, 16944C: bl button_draw for the last button */
        F(look_last_v) "push {lr}\n bl button_draw\n" SAVE "bl look_draw\n" BACK "pop {pc}\n"
        /* 1694C4, a button is pressed, r5 = its object (0 for ours): mov r0, r5 */
        F(look_new_v) "ldr r0, =0xC09C5A30\n ldr r0, [r0]\n sub r0, r0, #6\n cmp r0, #" STR(LOOKS) "\n movlo r5, #0xAC\n mullo r0, r5, r0\n"
        " ldrlo r5, =look_button\n addlo r5, r5, r0\n mov r0, r5\n bx lr\n"
        /* 1697C8: bl click_index, object -> number, stored at C09C5A30 */
        F(look_press_v) "ldr r1, =look_button\n sub r1, r0, r1\n cmp r1, #0xAC * " STR(LOOKS) "\n bhs click_index\n mov r0, #6\n"
        "1: subs r1, r1, #0xAC\n addhs r0, r0, #1\n bhs 1b\n ldr r1, =0xC09C5A30\n str r0, [r1]\n bx lr\n"
        /* 169728: bl tap_apply, r0 = event */
        F(look_tap_v) "ldr r1, =0xC09C5A30\n ldr r1, [r1]\n cmp r1, #6\n blo tap_apply\n b look_tap\n"
        /* 169770, loop over the buttons: add r0, r0, #1 and compare with 5 */
        F(look_count_v) "add r0, r0, #1\n cmp r0, #5 + " STR(LOOKS) "\n bx lr\n"
        /* 15FDC0, first word of the function that shows sample pictures: r0 = {list, number}, r1; five = this page */
        F(look_thumbs_v) "push {r4, r5, lr}\n ldr r4, [r0, #4]\n cmp r4, #5\n bne thumbs_2\n pop {r4, r5, lr}\n b look_thumbs\n"
        /* 2EB70, first word of text number -> text; r12 as the official word leaves it */
        F(look_text_v) "sub r12, r0, #" STR(0x1F0) "\n cmp r12, #" STR(LOOKS) "\n ldr r12, =0xC150B298\n bhs text_2\n push {r3, lr}\n bl look_text\n pop {r3, pc}\n"
        /* 487AC, the letter r12 is not in the table of the present style: mov r0, #0, then bl 2EB40 gives the record of the empty letter.
         * Ours have records for the styles 1 and 3; r0-r2, r12, lr are free here up to 487B4, where r0 = the record. */
        F(look_letter_v) "ldr r1, =look_letters\n"
        "1: ldr r0, [r1], #12\n cmp r0, #0\n bxeq lr\n cmp r0, r12\n bne 1b\n"
        " ldr r0, =0xC14098FC\n ldr r0, [r0]\n ldr r2, =0xC1414B98\n ldr r12, [r2, #4]\n cmp r0, r12\n ldreq r0, [r1, #-8]\n addeq pc, lr, #4\n"
        " ldr r12, [r2, #12]\n cmp r0, r12\n ldreq r0, [r1, #-4]\n addeq pc, lr, #4\n mov r0, #0\n bx lr\n .ltorg\n");

extern void look_film_v(void), look_matrix_v(void), look_gamma_v(void), look_conv_v(void), look_job_v(void), look_reset_v(void), look_set_v(void);
extern void look_page_v(void), look_value_v(void), look_last_v(void), look_new_v(void), look_press_v(void), look_tap_v(void), look_count_v(void);
extern void look_thumbs_v(void), look_text_v(void), look_letter_v(void);

#define JUMP 0xEA000000u
#define CALL 0xEB000000u
const struct { u32 at, old, op, to; } look_patches[] = {
    {0x3E6668, 0xEB000029, CALL, (u32)look_film_v},
    {0x3E5C18, 0xE5920044, JUMP, (u32)look_matrix_v},
    {0x3E6D9C, 0xE7910104, CALL, (u32)look_gamma_v},
    {0x041464, 0xE0810180, JUMP, (u32)look_conv_v},
    {0x044AD0, 0xEBFFF263, CALL, (u32)look_job_v},
    {0x043710, 0xE92D44F7, JUMP, (u32)look_reset_v},
    {0x15A80C, 0xE1A01004, CALL, (u32)look_set_v},
    {0x16936C, 0xEBFFFFA9, CALL, (u32)look_page_v},
    {0x1693A0, 0xEBFFB7B9, CALL, (u32)look_value_v},
    {0x169410, 0xEBFFB79D, CALL, (u32)look_value_v},
    {0x16946C, 0xEBFFB786, CALL, (u32)look_value_v},
    {0x1693E0, 0xEBFF85AE, CALL, (u32)look_last_v},
    {0x16944C, 0xEBFF8593, CALL, (u32)look_last_v},
    {0x1694C4, 0xE1A00005, CALL, (u32)look_new_v},
    {0x1697C8, 0xEBFFFF47, CALL, (u32)look_press_v},
    {0x169728, 0xEBFFFF9B, CALL, (u32)look_tap_v},
    {0x169770, 0xEB000075, CALL, (u32)look_count_v},
    {0x15FDC0, 0xE92D4030, JUMP, (u32)look_thumbs_v},
    {0x02EB70, 0xE59FC860, JUMP, (u32)look_text_v},
    {0x0487AC, 0xE3A00000, CALL, (u32)look_letter_v},
};
#define N (sizeof look_patches / sizeof look_patches[0])

void look_install(void)
{
    u32 k, at, slot;
    for (k = 0; k < N; k++)
        if (MEM32(VIEW + look_patches[k].at) != look_patches[k].old)       /* another program, or done already */
            return;
    dis_dsp();                                           /* nobody sees half of the changes */
    look_page();
    for (k = 0; k < N; k++) {
        at = look_patches[k].at;
        MEM32(VIEW + at) = look_patches[k].op | ((look_patches[k].to - at - 8) >> 2 & 0xFFFFFF);
        dcache_drop(at, at + 3);
    }
    icache_flush();
    ena_dsp();
    slot = slot_now();                                   /* chosen before the battery was out: show it from now on */
    if (look_number(COLOUR, slot)) {
        converter(COLOUR, slot);
        if (LV_ON == 1)
            live_apply(0);
    }
}
