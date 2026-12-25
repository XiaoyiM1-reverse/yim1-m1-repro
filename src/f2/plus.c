/* New functions without flashing: a file M1PLUS.BIN in the root folder of the card is copied into reserved RAM and started.
 *
 * Runs once after each switching on as a job of the camera's file task (21 KB stack), posted by live.c when recording begins
 * for the first time; no file, no effect.  The entry function has to return soon: other jobs wait behind it.
 *
 * File: u32 little endian: 0 "M1PL", 1 = 1, 2 length in bytes, 3 address PLUS, 4 entry, 5 makes the sum of all words 0,
 * 6 firmware it was made for, 7 free; then code and data. */
#include "m1fw.h"

#define PLUS_MARK 0x4C50314Du                            /* "M1PL" */
#define PLUS_FOR 0x32662D32u                             /* "2-f2" */

void plus_load(u32 *unused)
{
    volatile u32 *p = (volatile u32 *)(PLUS - 0x80000000u);          /* the same memory, not cached; PLUS itself is */
    u32 h[4], n, k, sum = 0;
    s32 bad;
    (void)unused;
    if (MEM32(CARD_READY) != 1)
        return;
    h[0] = h[1] = h[2] = h[3] = 0;
    if (file_open(h, "\\M1PLUS.BIN", 0))                 /* not there: result 1, nothing else happens */
        return;
    n = file_size(h);
    bad = n < 64 || n > PLUSMAX || n & 3;
    if (!bad) {
        dcache_clean(PLUS, PLUS + n - 1);                /* nothing old may be written back over the module */
        bad = file_read(h, (void *)p, n) || h[3] != n;
    }
    file_close(h);
    if (bad || p[0] != PLUS_MARK || p[1] != 1 || p[2] != n || p[3] != PLUS || p[4] < PLUS + 32 || p[4] >= PLUS + n || p[4] & 3 || p[6] != PLUS_FOR)
        return;
    for (k = 0; k < n / 4; k++)
        sum += p[k];
    if (sum)
        return;
    dcache_drop(PLUS, PLUS + n - 1);
    icache_flush();
    ((void (*)(void))p[4])();
}
