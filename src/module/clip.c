/* Live Photo: pictures and sound of the 1.5 s before the photo, stored behind it in the same file.  (When the camera shows
 * every new photo on its screen, a part after the photo would begin 2 s late; so there is only the part before it.)
 *
 * Recorder: every 10 ms in the task of 3.2-f2; a new live view picture goes through the JPEG hardware into a ring of 3.3 MB,
 * one directly behind the other, each padded to 512 bytes.  It never stops.  While the camera exposes and develops there simply
 * are no new live view pictures; the live view comes back before the photo is encoded and written.  While the photo itself is
 * being encoded the recorder keeps away from the JPEG hardware, and the photo's encoder waits for a picture that has begun.
 *
 * Which clip belongs to which file: the camera takes a record for every exposure (11DA14) and hands the photos to the save task
 * in the same order.  Both are counted.  The first exposure of a press gets a clip.
 *
 * Save task: it closes the photo as always, at once, so a complete normal photo is on the card.  Then it waits for its next
 * message with a time limit; when none comes it opens the file again, adds the clip and closes it.  Until that last
 * step the directory entry of the photo stays as it was.  Whoever needs the card in peace (playback, menu, switching off) sends
 * the save task its official "finish" message and so gets the clip finished first.
 *
 * File: photo | zeros up to a multiple of 512 | pictures, each padded to 512 | sound | index of 1024 bytes.
 * Index (u32, little endian): 0 "M1LV", 1 = 2, 2 number + 65536 (the page of 3.2-f2 then takes the file for a plain photo), 3 width,
 * 4 height, 5 length of the photo, 6 length of all pictures, 7 bytes of sound, 8.. {bytes, ms after the exposure (signed)} each,
 * 200 samples per second, 201 channels, 202 ms of the first sample after the exposure (signed), 210.. measurements,
 * 253 length of everything behind the photo, 254 "M1LV", last bytes 00 00 FF D9. */
#include "xh.h"
#ifdef HAVE_MTA
#include "../mta/mta_ui.h"
#define MTA_BUSY (mta_st.state >= 1 && mta_st.state <= 4)
#else
#define MTA_BUSY 0
#endif
#include "snd.h"

#define RING 0x1D203C00u
#define RINGSZ 0x34A800u                                 /* up to 1D54E400 */
#define MAXPIC 0x11800u
#define NPIC 256u                                       /* 8 s of live view: so long a clip may wait for the effects of its photo */
#define MAXCLIP 96u
#define NCLIP 4u
#define SIDE 0x01BD9000u                                 /* room for the sound of one clip, behind the work memory of the effects (filter.c) */
#define SIDESZ 0x26000u                                  /* 1.6 s */
#define PACE_MS 28u
#define BYTES_MS 1600u                                   /* the ring has to hold a clip and the beginning of the next one */
#define BEFORE 1500
#define DARK 8000                                        /* so long after a shot the recorder waits for the official word that live view runs */
#define STALE 25000                                      /* nobody has fetched the clip for so long: its pictures may go */
#define ROOM 0x19000000u                                 /* 400 MB: with less free on the card photos stay as they are */
#define PIECE 0x20000u                                   /* 128 KB */
#define MARK 0x564C314Du
#define E_TIME (-50)
#define OF_TWO ~0u
#define WAITS_MSG 0xC09CF174u                            /* TCB +28 of a task that waits for a message */

#define LV_ON MEM8(0xC14C76D2)
#define LV_RUNS MEM8(0xC1513614)                         /* FE834 has started the live view, FE91C (exposure, menu) stops it */
#define FREEZE MEM8(0xC14C8DCC)                          /* the camera holds a still picture on the screen */
#define OLD_WAY MEM32(0xC14098A0)                        /* photos (HDR) that are written by the other writer */
#define FREE_KB MEM32(0xC14010E4)
#define SAVELOCK MEM32(0xC140E5CC)
#define FILENAME ((volatile const char *)0xC14093F0)     /* name of the file closed last: 8 + 3 characters */
#define FOLDER ((volatile const char *)0xC14038D4)       /* 8 characters */

enum { FREE, SHOT, FILED };                              /* nothing, exposure has begun, photo is on the card */
struct pic { u32 at, size, time; };
struct clip {
    u32 state, n, shot, first, over, back, size, closed;
    /* n number of the exposure; first = first picture; times: exposure, the shot is over, first picture after it */
    char path[40];
};
static volatile struct pic pics[NPIC];                   /* picture number k in entry k % NPIC */
static volatile struct clip clips[NCLIP];
static volatile struct { volatile struct clip *of; u32 bytes, begin; } side;             /* the clip whose sound lies in SIDE, 0 = none; time of the first sample */
static volatile u32 base, next, head;                    /* pictures base..next-1 are valid; head = where the next one goes */
static volatile u32 made, saved, current;                /* exposures begun, photos that reached the save task, the one it has now */
static volatile u32 synced, pressed, busy, polled;
static volatile u32 calm;                                /* the encoder's task only calculates (filter.c) */
static volatile u32 again;                               /* the live view has been started again since the last exposure */
static volatile u32 job, taken, dark;                    /* photo_job runs; it has begun an exposure; when it was over, 0 = live view is back */
static volatile u32 last, tseen, seen, tlast, width, height, quality;
static volatile u32 fresh, good, bad, full, polite, spent, longest, stored, enc_waits, breaks;      /* measurements */
static u32 idx[256] __attribute__((aligned(512)));
/* What is being written: fixed before the first piece goes to the card, so that the work can stop for a photo and go on behind it.
 * A press makes the camera end its save task first and wait for that; the shutter must not wait for 3 MB. */
static struct {
    u32 n, count, from, first, sound, part[4], done;
    /* number of the exposure, pictures (0 = nothing planned), first of them, time of the first sample, bytes of sound and where
     * they lie, bytes behind the photo that are on the card already */
} plan;

static u32 pad(u32 n) { return (n + 511) & ~511u; }

/* After switching off and on the kernel starts anew, but the memory keeps its contents: the entry address in the table alone
 * would still look right, the state byte is 0 then. */
u32 alive(void)
{
    u32 id = F2_ID;
    return id - 1 < 0x1F4 && MEM32(TCB(id) + 0x14) == (u32)f2_task && MEM8(TCB(id) + 0x23) && F2_PLUS == OURS;
}

void start(void)
{
    u32 k;
    if (alive())
        return;
    f2_start();                                          /* creates the task if there is none and clears its variables */
    for (k = 0; k < NCLIP; k++)
        clips[k].state = FREE;
    side.of = 0;
    synced = pressed = busy = polled = job = taken = dark = seen = last = head = 0;
    base = next;
    quality = 75;
    snd_reset();
    F2_PLUS = OURS;                                      /* from here on the recorder works */
}

static void start_job(u32 *unused)
{
    (void)unused;
    start();
}

void start_soon(void)
{
    u32 d = 0;
    if (!alive())
        file_job(start_job, &d, 4);
}

static u32 open_clips(void)
{
    u32 k, n = 0;
    for (k = 0; k < NCLIP; k++)
        n += clips[k].state != FREE;
    return n;
}

u32 clip_busy(void)
{
    u32 k, n = 0;
    if (alive())
        for (k = 0; k < NCLIP; k++)
            n |= clips[k].state != FREE && clips[k].back;
    return n;
}

/* from an exposure until the live view is back the screen may show the new photo: nothing of ours is drawn then */
u32 photo_shown(void)
{
    return (job && taken) || (dark && !LV_RUNS && !again && now_ms() - dark <= DARK);
}
void shot_forget(void) { job = taken = dark = 0; }       /* user interface task, before the first key: the camera was switched off during a photo */

/* does the task wait for its next message? also 1 if there is no such task or it has not been started or has ended (state 8) */
static u32 rests(u32 var)
{
    u32 id = MEM32(var), s;
    if (id - 1 >= 0x1F4)
        return 1;
    s = MEM8(TCB(id) + 0x23);
    return !s || s == 8 || (s == 2 && MEM32(TCB(id) + 0x28) == WAITS_MSG);
}

#define DEVELOPER 0xC09B0688u                            /* 120D0C */
#define ENCODER 0xC09B068Cu                              /* 121930 */
#define SAVER 0xC09B0690u                                /* 121D34 */

/* there is no such task, it has not been started or it has ended: nobody will fetch what waits for it */
static u32 gone(u32 var)
{
    u32 id = MEM32(var), s = id - 1 < 0x1F4 ? MEM8(TCB(id) + 0x23) : 0;
    return !s || s == 8;
}

static u32 no_photo_on_its_way(void)
{
    return rests(DEVELOPER) && rests(ENCODER) && rests(SAVER);
}
u32 photos_rest(void) { return !job && no_photo_on_its_way(); }
u32 recorder_rests(void) { return !busy || !alive(); }   /* no live picture is in the JPEG hardware */

/* the sound ring keeps everything from the oldest clip on that still needs it there */
static void hold_oldest(void)
{
    u32 k, t = 0;
    dis_dsp();
    for (k = 0; k < NCLIP; k++)
        if (clips[k].state != FREE && side.of != &clips[k] && (!t || (s32)(clips[k].shot - t) < 0))
            t = clips[k].shot;
    if (t)
        snd_hold(t - BEFORE - 100);
    else
        snd_release();
    ena_dsp();
}

static void let_go(volatile struct clip *c)              /* the clip is stored or not wanted */
{
    c->state = FREE;
    if (side.of == c)
        side.of = 0;
    hold_oldest();
}

static volatile u32 *copy(volatile u32 *to, u32 from, u32 n)
{
    volatile u32 *f = (volatile u32 *)(VIEW + from);
    for (n /= 4; n; n--)
        *to++ = *f++;
    return to;
}

/* Recorder: the ring is full, because the oldest clip has to wait so long for its photo (the effects are being calculated).  Its sound moves to
 * another place, and the ring goes on.  1 = done. */
u32 sound_aside(void)
{
    volatile struct clip *c = 0;
    u32 k, n, part[4], first;
    for (k = 0; k < NCLIP; k++)
        if (clips[k].state != FREE && (!c || (s32)(clips[k].shot - c->shot) < 0))
            c = &clips[k];
    if (side.of || !c || c->first == next || (plan.count && plan.n == c->n) || fx_robbed())             /* the room is taken; no pictures; it is just being written */
        return 0;
    n = snd_range(pics[c->first % NPIC].time, c->shot, part, &first);
    if (!n || n > SIDESZ)
        return 0;
    copy(copy((volatile u32 *)(VIEW + SIDE), part[0], part[1]), part[2], part[3]);
    side.begin = first;
    side.bytes = n;
    side.of = c;
    hold_oldest();
    return 1;
}

/* does picture n lie where a new one at this place could reach? */
static u32 touches(u32 n, u32 at)
{
    u32 a = pics[n % NPIC].at;
    return a < at + MAXPIC && a + pad(pics[n % NPIC].size) > at;
}

/* Where the next picture goes; -1 = not now.  The pictures of a clip that is not on the card yet stay where they are; those taken since
 * then go round in the room that is left, the oldest of them make place.  So base..next-1 are the pictures for the next clip, and the
 * ones of a waiting clip (first.. up to its exposure) are valid whether base has passed them or not. */
static s32 place(u32 t)
{
    u32 at = head, n, k, turns = 0;
    if (at + MAXPIC > RINGSZ)
        at = 0;
    for (k = 0; k < NCLIP; k++) {
        volatile struct clip *c = &clips[k];
        u32 hit = 0;
        if (c->state == FREE)
            continue;
        if (next - c->first >= NPIC - 1) {               /* no free line in the table */
            if (!c->back || t - c->back <= STALE)
                return -1;
            c->first = next;                             /* nobody has fetched it for so long: store() will find no pictures */
        }
        for (n = c->first; n != next && (s32)(pics[n % NPIC].time - c->shot) <= 0; n++)
            if (touches(n, at)) {
                if (c->back && t - c->back > STALE) {
                    c->first = next;
                    break;
                }
                hit = 1;                                 /* behind this one, not behind the whole clip: its pictures may lie around the place of an older clip */
                at = pics[n % NPIC].at + pad(pics[n % NPIC].size);
                if (at + MAXPIC > RINGSZ)
                    at = 0;
            }
        if (!hit)
            continue;
        if (++turns > 2 * NCLIP)                         /* all of the room belongs to waiting clips */
            return -1;
        k = ~0u;                                         /* look at all clips again with the new place */
    }
    for (n = k = base; n != next; n++)
        if (touches(n, at))
            k = n + 1;
    base = next - k >= NPIC ? next - NPIC + 1 : k;
    return (s32)at;
}

/* every 10 ms, called by the task of 3.2-f2 in place of its own recorder */
void step(void)
{
    u32 a, w, h, t, d, k, on, room;
    s32 n, at;
    if (F2_PLUS != OURS)
        return;
    on = (live_on() || open_clips()) && LV_ON && !MOVIE && !HDR && !net_active() && !panorama();
    snd_step(on && (PAGE_NOW == PHOTO_PAGE || open_clips()));
    if (!on) {
        if (panorama())                                  /* it uses the memory of our pictures */
            for (k = 0; k < NCLIP; k++)
                clips[k].first = next;
        if (panorama() || !open_clips())
            base = next;
        return;
    }
    /* From the exposure on the picture memory belongs to the photo, until the live view runs again: at the end of photo_job, or,
     * when the camera shows the new photo first ("auto playback"), some seconds later. */
    if (dark && (LV_RUNS || again || now_ms() - dark > DARK))
        dark = 0;
    if (FREEZE || (job && taken) || dark) {
        seen = 0;
        return;
    }
    for (k = 0; k < NCLIP; k++)                          /* an exposure that never became a photo of the usual kind */
        if (clips[k].state == SHOT && clips[k].back && now_ms() - clips[k].back > STALE && no_photo_on_its_way())
            let_go(&clips[k]);
    a = cur_frame();
    if (!a || a >= VIEW >> 2 || a == last)
        return;
    t = now_ms();
    seen = t - tseen < 250 ? seen + 1 : 0;               /* only while the hardware really delivers new pictures */
    tseen = t;
    last = a;
    fresh++;
    if (seen < 3 || t - tlast < PACE_MS)
        return;
    frame_size(&w, &h, 0);
    if (w != width || h != height) {                     /* all pictures in the ring have one size */
        if (open_clips())
            return;
        width = w;
        height = h;
        base = next;
    }
    at = place(t);
    if (at < 0) {
        full++;
        return;
    }
    busy = 1;                                            /* first say so, then look: photo_encoder() and the contact sheet do it the other way round */
    if ((!rests(ENCODER) && !calm) || OLD_WAY || (HAVE_TWO && sheet.state == 1) || dump.state == DUMP_BUSY || MTA_BUSY) {
        busy = 0;
        polite++;
        return;
    }
    room = t - tlast;
    room = (room > 48 ? 48 : room) * (open_clips() ? BYTES_MS / 2 : BYTES_MS);           /* less room while a clip waits for the card */
    tlast = t;
    n = hw_jpeg(a << 2, RING + (u32)at, w, h, quality, 0, MAXPIC);
    busy = 0;
    d = now_ms() - t;
    spent += d;
    if (d > longest)
        longest = d;
    if (n > 0 && (u32)n <= MAXPIC && MEM16(VIEW + RING + (u32)at) == 0xD8FF) {
        volatile struct pic *p = &pics[next % NPIC];
        p->at = (u32)at;
        p->size = (u32)n;
        p->time = t;
        head = (u32)at + pad((u32)n);
        next++;
        good++;
        for (k = 0; k < NCLIP; k++)
            if (clips[k].state != FREE && !clips[k].back && clips[k].over && (s32)(t - clips[k].over) > 0)
                clips[k].back = t;
        if ((u32)n > room)
            quality = quality > 40 ? quality - 5 : 35;
        else if ((u32)n < room / 4 * 3 && quality < 85)
            quality += 5;
    } else {
        bad++;
        quality = quality > 45 ? quality - 10 : 35;
    }
}

/* half press: end of that job */
void half_press(void)
{
    if (live_on())
        start();
}

/* The official word LV_RUNS stays 0 when the live view starts behind the last picture of a burst; this place is passed always. */
void live_view_back(void)
{
    again = 1;
}

/* photo_job begins ... */
void before_shot(void)
{
    u32 k;
    roll_quiet();
    if (live_on())
        start();
    if (no_photo_on_its_way()) {                         /* both counters have to be equal */
        saved = made;
        synced = 1;
        for (k = 0; k < NCLIP; k++)
            if (clips[k].state == SHOT)
                let_go(&clips[k]);
    }
    two_before();
    taken = 0;
    job = 1;
    pressed = 1;
}

static void store(volatile struct clip *c);
static volatile struct clip *waiting(void);

/* ... and is over: the exposures are done */
void after_shot(void)
{
    volatile struct clip *c;
    u32 k, t = now_ms() | 1;
    pressed = 0;
    if (taken)
        dark = t;
    job = 0;
    two_after();
    snd_burst_over();
    for (k = 0; k < NCLIP; k++)
        if (clips[k].state != FREE && !clips[k].over)
            clips[k].over = t;
    /* The press has ended the save task in the middle of a clip, but no photo came that would start it again: do its work here. */
    for (k = 0; k < NCLIP && !taken && alive() && gone(SAVER) && (c = waiting()); k++)
        store(c);
}

/* the camera takes a record: an exposure begins */
void exposure(void)
{
    volatile struct clip *f = 0;
    u32 n = made++, t = now_ms(), k, i;
    taken = 1;
    again = 0;
    roll_exposed();
    if (!alive())
        return;
    if (!pressed) {                                      /* the second and later photos of a burst have no clip */
        if (job)                                         /* not for the exposures of a time lapse: nothing would end it */
            snd_next_shot();
        return;
    }
    pressed = 0;
    for (k = 0; k < NCLIP; k++)
        if (clips[k].state == FREE)
            f = &clips[k];
    if (!f || !synced || !live_on() || HDR)
        return;
    for (i = base; i != next && (s32)(t - pics[i % NPIC].time) > BEFORE; i++)
        ;
    f->n = n;
    f->shot = t;
    f->first = i;
    f->over = f->back = f->size = f->closed = 0;
    f->state = SHOT;
    hold_oldest();
}

static void end_picture(void)                            /* let a picture of ours that has begun come to its end */
{
    u32 k;
    for (k = 0; busy && k < 50; k++) {
        enc_waits++;
        dly_tsk(2);
    }
}
void encoder_calm(u32 on)
{
    calm = on;
    if (!on)
        end_picture();
}
void photo_encoder(void)                                 /* the photo's encoder has got a message */
{
    calm = 0;
    end_picture();
    two_room();
}

/* save task, the file of a photo has just been closed; jpg = where the file begins in memory; what: bits 0..7 kind of the file, 0 = JPEG, bit 28: not
 * everything has reached the card (the official function that closes the file says 1 all the same) */
void file_closed(s32 ok, u32 jpg, u32 size, u32 what)
{
    volatile struct clip *c;
    u32 k, i, m;
    if (current == OF_TWO)
        return;
    if (what >> 28 & 1)
        ok = 0;
    roll_closed(ok == 1, !(what & 255));
    if (ok != 1 || !alive() || MEM16(jpg) != 0xD8FF)
        return;
    for (m = 0; m < NCLIP; m++) {
        c = &clips[m];
        if (c->state != SHOT || c->n != current)
            continue;
        for (k = 0; k < 6; k++)
            c->path[k] = "\\DCIM\\"[k];
        for (i = 0; i < 8 && FOLDER[i] > ' '; i++)
            c->path[k++] = FOLDER[i];
        c->path[k++] = '\\';
        for (i = 0; i < 8 && FILENAME[i] > ' '; i++)
            c->path[k++] = FILENAME[i];
        c->path[k++] = '.';
        for (i = 8; i < 11 && FILENAME[i] > ' '; i++)
            c->path[k++] = FILENAME[i];
        c->path[k] = 0;
        c->size = size;
        c->closed = now_ms();
        c->state = FILED;
    }
}

static u32 at, stopped;

static s32 put(u32 *h, const void *from, u32 n)
{
    u32 res[2], m = plan.done > at ? plan.done - at : 0;
    if (m > n)
        m = n;                                           /* written before the interruption */
    at += m;
    n -= m;
    for (from = (const char *)from + m; n; n -= m, from = (const char *)from + m) {
        if (pressed) {
            stopped = 1;
            return 0;
        }
        if (MEM32(CARD_READY) != 1)                      /* card pulled out */
            return 0;
        m = n > PIECE ? PIECE : n;
        res[0] = res[1] = 0;
        api_write(h, from, m, res);
        if (res[0] & 9 || h[3] != m)
            return 0;
        plan.done = at += m;
    }
    return 1;
}

/* save task: open the closed photo again, add the clip, close it */
static void store(volatile struct clip *c)
{
    u32 h[4], i, k, n, a, len, from, begun = now_ms();
    volatile struct pic *p;
    if (!plan.count || plan.n != c->n) {
        from = c->first;
        for (n = 0; from + n != next && n < NPIC && (s32)(pics[(from + n) % NPIC].time - c->shot) <= 0; n++)
            ;
        if (n > MAXCLIP) {
            from += n - MAXCLIP;
            n = MAXCLIP;
        }
        if (n < 8 || free_bytes() < ROOM)
            goto out;
        dis_dsp();                                       /* from here on its sound stays where it is */
        plan.n = c->n;
        plan.count = n;
        plan.from = from;
        plan.done = 0;
        if (side.of == c) {
            plan.sound = plan.part[1] = side.bytes;
            plan.part[0] = SIDE;
            plan.part[2] = plan.part[3] = 0;
            plan.first = side.begin;
        } else
            plan.sound = snd_range(pics[from % NPIC].time, c->shot, plan.part, &plan.first);
        ena_dsp();
    }
    n = plan.count;
    from = plan.from;
    if (MEM32(CARD_READY) != 1)
        goto out;
    h[0] = h[1] = h[2] = h[3] = 0;
    at = stopped = 0;
    sem_take(SAVELOCK, 1, -1);
    if (file_open(h, (const char *)c->path, 3))
        goto given;
    for (k = 0; k < 256; k++)
        idx[k] = 0;
    if (file_size(h) != c->size + plan.done || !put(h, idx, -c->size & 511))
        goto shut;
    a = len = 0;                                         /* pictures that lie one behind the other go in one piece */
    for (i = 0; i < n; i++) {
        p = &pics[(from + i) % NPIC];
        if (len && p->at != a + len) {
            if (!put(h, (const void *)(VIEW + RING + a), len))
                goto shut;
            len = 0;
        }
        if (!len)
            a = p->at;
        len += pad(p->size);
        idx[6] += pad(p->size);
        idx[8 + 2 * i] = p->size;
        idx[9 + 2 * i] = p->time - c->shot;
    }
    if (!put(h, (const void *)(VIEW + RING + a), len))
        goto shut;
    if (plan.sound) {
        if (!put(h, (const void *)(VIEW + plan.part[0]), plan.part[1]) || !put(h, (const void *)(VIEW + plan.part[2]), plan.part[3]))
            goto shut;
        idx[7] = plan.sound;
        idx[200] = 48000;
        idx[201] = 1;
        idx[202] = plan.first - c->shot;
    }
    idx[0] = MARK;
    idx[1] = 2;
    idx[2] = n | 0x10000;
    idx[3] = width;
    idx[4] = height;
    idx[5] = c->size;
    idx[210] = fresh;
    idx[211] = good;
    idx[212] = bad;
    idx[213] = full;
    idx[214] = polite;
    idx[215] = spent;
    idx[216] = longest;
    idx[217] = quality;
    idx[218] = enc_waits;
    idx[219] = next - base;
    idx[220] = stored++;
    idx[221] = c->over - c->shot;
    idx[222] = c->back ? c->back - c->shot : 0;
    idx[224] = c->closed - c->shot;
    idx[225] = begun - c->shot;
    idx[226] = now_ms() - begun;
    idx[227] = breaks;
    snd_report(idx + 230);
    fx_report(idx + 242);
    idx[253] = (-c->size & 511) + idx[6] + idx[7] + 1024;
    idx[254] = MARK;
    idx[255] = 0xD9FF0000u;
    put(h, idx, 1024);
shut:
    file_close(h);
    if (!stopped)
        FREE_KB = free_kb(1);
given:
    sem_give(SAVELOCK, 1);
    if (stopped) {                                       /* for a photo; the rest follows after its exposure */
        breaks++;
        return;
    }
out:
    plan.count = 0;
    let_go(c);
}

static volatile struct clip *waiting(void)
{
    volatile struct clip *c = 0;
    u32 k;
    for (k = 0; k < NCLIP; k++)
        if (clips[k].state == FILED && (!c || (s32)(clips[k].n - c->n) < 0))
            c = &clips[k];
    return c;
}

/* save task, before it waits for its next message: how long to wait */
s32 next_limit(s32 ms)
{
    u32 k;
    polled = 0;
    if (!alive())
        return ms;
    for (k = 0; k < NCLIP; k++)                          /* that photo is done and had no JPEG file */
        if (clips[k].state == SHOT && (s32)(clips[k].n - saved) < 0)
            let_go(&clips[k]);
    polled = waiting() != 0;
    return polled ? 20 : ms;
}

/* ... and after it; 1 = wait again */
u32 next_came(s32 e, u32 *msg)
{
    volatile struct clip *c;
    u32 k, type;
    if (e) {
        if (!polled || e != E_TIME)
            return 0;
        c = waiting();
        if (c && !pressed)                               /* never between a press and its exposure: that would delay the photo */
            store(c);
        return 1;
    }
    type = MEM32(*msg + 4);
    if (type == 1 && MEM32(*msg + 0x88) == (u32)two_written) {             /* the joined picture of a pair: no exposure belongs to it */
        current = OF_TWO;
        return 0;
    }
    if (type == 2)                                       /* "look at the free space": comes behind every photo */
        return 0;
    if (type == 3) {                                     /* "finish": the task ends itself after this one */
        roll_flush();
        if (alive())                                     /* before a photo the camera sends this too: then there is no time for clips */
            while (!pressed && (c = waiting()))
                store(c);
        for (k = 0; k < NCLIP && !pressed; k++)          /* no photo comes any more */
            if (clips[k].state == SHOT)
                let_go(&clips[k]);
        return 0;
    }
    current = saved++;
    return 0;
}
