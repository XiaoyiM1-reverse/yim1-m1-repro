/* Live Photo, camera side: keep the last seconds of the live view as small JPEGs in RAM and store them behind the photo.
 *
 * Nothing here runs before the first half press after power-on: that press creates the task.  The pictures lie in the last
 * 3.3 MB of the still work area, whose end is moved down in all five literals that name it (HOOKS in tools/build_f2.py).
 * State, index, stack and a loaded module lie in a part of the memory that the firmware reserves and never uses.
 *
 * How the camera takes a photo: half press = job 7D548, full press = job 7D650 -> 7F144 (returns when the exposures are
 * over).  Normal photos are developed by a chain of tasks and written by the save task 121D34; C1513908 counts the pictures
 * in that chain.  Only HDR goes the old way: writer 33658, count C14098A0.
 *
 * File: photo | zeros up to a multiple of 512 | pictures, one per 71680 bytes | raw frame (once) | index block of 1024 bytes.
 * Index (u32, little endian): 0 "M1LV", 1 version, 2 number, 3 width, 4 height, 5 length of the photo, 6 length of all
 * pictures, 8.. {offset behind the photo, bytes, ms before the shutter} each, 160.. measurements, 200.. raw frame,
 * 253 length of everything behind the photo, 254 "M1LV", last bytes 00 00 FF D9.  The camera looks for the end of a picture
 * from the end of the file backwards; with FF D9 there it is found at once (notes/pb_show.md). */
#include "m1fw.h"

#define RING 0x1D203C00u
#define RINGEND 0x1D54E400u
#define VIEW 0x40000000u                                 /* uncached */
#define NSLOT 38
#define SLOTSZ 0x11800u                                  /* 71680 = 140 sectors */
#define SLOT(i) (RING + (u32)(i) * SLOTSZ)
#define RAW (RING + NSLOT * SLOTSZ)
#define RAWSZ 691200u
#define PACE_MS 38u                                      /* with the 10 ms step: 20 pictures a second */
#define KEEP_MS 2200u
#define QUALITY 85u
#define ROOM 0x19000000u                                 /* 400 MB: with less free on the card photos stay as they are */
#define MARK 0x564C314Du                                 /* "M1LV" */
#define TCB(id) (0xC15BC2B0u + 0x74u * (id))             /* the kernel's task table: entry address +14, state +23 (0 = no task) */

enum { OFF, REC, FROZEN, DONE };                         /* no task, recording, waiting for the photo file, nothing to store */
struct slot { u32 size, time; };
struct ring {
    u32 state, head, count, w, h, last, tlast, shot, busy, over, seen, tseen, q, id, raw, rawtime;
    u32 polls, fresh, good, bad, msum, mmax, addr[4], lag, waits, plus;
    struct slot s[NSLOT];
};
#define R ((volatile struct ring *)(VIEW + SAFE))
#define IDX (SAFE + 0x800)
#define STACK (0xC0000000u + SAFE + 0x1000)
#define STACKSZ 0xE00
_Static_assert(RAW + RAWSZ <= RINGEND && sizeof(struct ring) <= 0x800 && (STACK & 0xFFFFFFF) + STACKSZ <= (PLUS & 0xFFFFFFF), "layout");

#define MOVIE MEM8(0xC1401123)
#define LV_ON MEM8(0xC14C76D2)
#define FREEZE MEM8(0xC14C8DCC)                          /* the camera holds a still picture on the screen */
#define HANDLE MEM32(0xC1409884)
#define PENDING (*(volatile s32 *)0xC14098A0 + *(volatile s32 *)0xC1513908)     /* pictures not yet written, old way + new way */

/* 32 bytes at a time; n is a multiple of 32, both addresses of 4 */
static void copy32(u32 dst, u32 src, u32 n)
{
    __asm__ volatile("1: ldmia %1!, {r4-r11}\n\tstmia %0!, {r4-r11}\n\tsubs %2, %2, #32\n\tbne 1b"
                     : "+r"(dst), "+r"(src), "+r"(n) : : "r4", "r5", "r6", "r7", "r8", "r9", "r10", "r11", "cc", "memory");
}

static void forget(volatile struct ring *r)
{
    r->count = 0;
    r->head = 0;
}

extern void plus_load(u32 *);

void live_step(void)
{
    volatile struct ring *r = R;
    u32 a, w, h, t, i, d;
    s32 n;
    if (r->state != REC) {
        if (r->over && PENDING <= 0) {
            forget(r);
            r->over = 0;
            r->state = REC;
        }
        return;
    }
    if (!r->plus) {                                      /* once, and never while a photo is on its way to the card */
        r->plus = 1;
        d = 0;
        file_job(plus_load, &d, 4);
    }
    if (MOVIE || !LV_ON || FREEZE || net_active() || panorama()) {      /* a panorama uses the memory of our pictures */
        forget(r);
        return;
    }
    r->polls++;
    a = cur_frame();
    if (!a || a >= VIEW >> 2 || a == r->last)
        return;
    t = now_ms();
    r->seen = t - r->tseen < 100 ? r->seen + 1 : 0;      /* only while the hardware really delivers new pictures */
    r->tseen = t;
    r->last = a;
    r->addr[r->fresh++ & 3] = a;
    if (r->seen < 3 || t - r->tlast < PACE_MS)
        return;
    frame_size(&w, &h, 0);
    if (w != r->w || h != r->h || t - r->tlast > 500) {
        r->w = w;
        r->h = h;
        forget(r);
    }
    r->tlast = t;
    i = r->head;
    if (i >= NSLOT)
        return;
    if (r->count >= NSLOT)
        r->count = NSLOT - 1;                            /* the oldest picture is about to be overwritten */
    r->busy = 1;
    n = r->state == REC ? hw_jpeg(a << 2, SLOT(i), w, h, r->q, 0, SLOTSZ) : 0;
    d = now_ms() - t;
    r->msum += d;
    if (d > r->mmax)
        r->mmax = d;
    if (n > 0 && r->state == REC) {
        r->s[i].size = (u32)n;
        r->s[i].time = t;
        r->head = i + 1 == NSLOT ? 0 : i + 1;
        r->count++;
        r->good++;
        if (!r->raw && r->count == 10 && w * h * 2 == RAWSZ) {      /* one frame as it lies in memory, once */
            copy32(VIEW + RAW, VIEW + (a << 2), RAWSZ);
            r->rawtime = t;
            r->raw = 1;
        }
    }
    r->busy = 0;
    if (n <= 0) {
        r->bad++;
        if (r->q > 35)
            r->q -= 10;                                  /* too big for the slot: coarser */
    } else if ((u32)n < SLOTSZ * 5 / 8 && r->q < QUALITY)
        r->q += 5;
}

void live_task(void)
{
    for (;;) {
        live_step();
        dly_tsk(10);
    }
}

/* After switching off and on the kernel starts anew, but the memory keeps its contents: the entry address in the table alone
 * would still look right, the state byte is 0 then. */
static s32 running(void)
{
    u32 id = R->id;
    return id - 1 < 0x1F4 && MEM32(TCB(id) + 0x14) == (u32)live_task && MEM8(TCB(id) + 0x23);
}

static void start(u32 state)
{
    static const u32 pk[8] = {0, 0x21, (u32)live_task, 0x13, STACKSZ, 0, 0, STACK};
    volatile u32 *p = (volatile u32 *)R;
    u32 k;
    s32 id;
    for (k = 0; k < sizeof(struct ring) / 4; k++)
        p[k] = 0;
    id = acre_tsk(pk);
    if (id > 0) {
        R->q = QUALITY;
        R->state = state;
        R->id = (u32)id;
        sta_tsk((u32)id, 0);
    }
}

/* half press */
void live_start(void)
{
    if (!running())
        start(REC);
}

/* full press, before the camera does anything */
void live_freeze(void)
{
    volatile struct ring *r = R;
    s32 k;
    if (!running()) {
        start(DONE);                                     /* no half press before: recording begins after this photo */
        return;
    }
    r->over = 0;
    if (r->state != REC)
        return;
    r->state = PENDING > 0 ? DONE : FROZEN;
    r->shot = now_ms();
    r->lag = r->shot - r->tlast;
    for (k = 0; r->busy && k < 20; k++)                  /* the JPEG hardware has to be free for the photo */
        dly_tsk(2);
    r->waits = (u32)k;
}

/* the exposures are over; recording goes on when all files are written */
void live_resume(void)
{
    if (running())
        R->over = 1;
}

/* in place of the call of the photo job's function */
s32 live_shot(u32 a)
{
    s32 r;
    live_freeze();
    r = photo_job(a);
    live_resume();
    return r;
}

static s32 put_file(u32 off, u32 n)
{
    u32 h[4], res[2];
    if (!n)
        return 1;
    if (MEM32(CARD_READY) != 1)                          /* card pulled out */
        return 0;
    h[0] = HANDLE;
    h[1] = h[2] = h[3] = 0;
    res[0] = res[1] = 0;
    api_write(h, (const void *)(VIEW + off), n, res);
    return !(res[0] & 9) && h[3] == n;
}

/* in the task that has just written a photo file, in place of the call that closes it: jpg = where the file begins in memory */
s32 live_close(u32 mode, u32 jpg, u32 size)
{
    volatile struct ring *r = R;
    volatile u32 *x = (volatile u32 *)(VIEW + IDX);
    u32 k, i, first, n = 0, pos, m, ago, from, len;
    if (running() && r->state == FROZEN && MEM16(jpg) == 0xD8FF) {
        r->state = DONE;
        if (free_bytes() < ROOM)
            goto end;
        for (k = 0; k < 256; k++)
            x[k] = 0;
        pos = -size & 511;                               /* every part starts on a sector */
        if (!put_file(IDX, pos))
            goto end;
        if (r->count >= 8 && r->count <= NSLOT && r->head < NSLOT) {
            first = r->head + NSLOT - r->count;
            if (first >= NSLOT)
                first -= NSLOT;
            from = first;
            len = 0;                                     /* written in one or two pieces, whole slots except the last of each */
            for (k = 0, i = first; k < r->count; k++) {
                m = (r->s[i].size + 511) & ~511u;
                ago = r->shot - r->s[i].time;
                if (m <= SLOTSZ && ago <= KEEP_MS && MEM16(VIEW + SLOT(i)) == 0xD8FF) {
                    x[8 + 3 * n] = pos + len;
                    x[9 + 3 * n] = r->s[i].size;
                    x[10 + 3 * n] = ago;
                    n++;
                }
                i++;
                if (i == NSLOT || k + 1 == r->count) {
                    if (m > SLOTSZ)
                        m = SLOTSZ;
                    if (!put_file(SLOT(from), len + m))
                        goto end;
                    pos += len + m;
                    from = i = 0;
                    len = 0;
                } else
                    len += SLOTSZ;
            }
        }
        x[6] = pos;
        if (r->raw == 1) {
            r->raw = 2;
            if (!put_file(RAW, RAWSZ))
                goto end;
            x[200] = pos;
            x[201] = RAWSZ;
            x[202] = r->shot - r->rawtime;
            pos += RAWSZ;
        }
        x[0] = MARK;
        x[1] = 1;
        x[2] = n;
        x[3] = r->w;
        x[4] = r->h;
        x[5] = size;
        for (k = 0; k < 12; k++)                         /* polls .. waits */
            x[160 + k] = (&r->polls)[k];
        x[172] = r->q;
        x[173] = r->count;
        x[174] = now_ms() - r->shot;
        x[253] = pos + 1024;
        x[254] = MARK;
        x[255] = 0xD9FF0000u;
        put_file(IDX, 1024);
    }
end:
    return close_photo(mode);
}

/* the old way (HDR): the picture is the first one of the write queue */
s32 live_append(u32 mode) { return live_close(mode, MEM32(0xC14011D4), MEM32(0xC14014F4)); }
s32 live_append1(void) { return live_append(1); }

__asm__(".text\n"
        /* 7D564, half press: a jump at the end of the job, arguments of the next function in r0-r2 */
        ".global live_half_v\nlive_half_v: push {r0-r3, r12, lr}\n bl live_start\n pop {r0-r3, r12, lr}\n b half_job\n"
        /* 121EB4, save task: r7 = list of the file's parts, address of the first at +4; r11 = length */
        ".global live_append_v\nlive_append_v: ldr r1, [r7, #4]\n mov r2, r11\n b live_close\n");
