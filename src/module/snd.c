/* The microphone beside the live view.
 *
 * The converter of the chip is on from the moment the camera is switched on (48000 Hz, 16 bit, 2 channels, 407F58); a movie only starts
 * the block 30150000 that writes the samples into memory.  This does the same with the same register values, into 1 s of our own memory,
 * round and round, and copies the new samples every 10 ms into a ring of 6 s, one channel.
 *
 * The block is shared with every sound the camera plays and with the movie.  Rules:
 *  - nothing here waits, takes a lock of the firmware or changes one of its state variables, except C15ABDE4 (buffer address), which every
 *    user of the block sets anew.  C15ABDE4 = our buffer means: the registers are still ours.
 *  - 4015CC is the official question "is the block still busy?", asked by everybody who wants it (beeps, shutter sound, movie, playback,
 *    voice memo), partly in loops without end.  The question itself ends our recording first (snd_ask).
 *  - a gap is filled with silence, so the sample number always follows the clock. */
#include "snd.h"

extern u32 playing(void);                                /* FFD34: a sound is on its way */
extern void pcm_clock(u32 on);                           /* 400A74 */
extern void pcm_port(u32 kind, u32 x);                   /* 400768 */
extern void pcm_buffer(u32 start, u32 end, u32 step);    /* 400CE0, all >> 2 */
extern void codec_reg(u32 reg, u32 value);               /* 408838 */

#define P(x) MEM32(0x30150000u + (x))
#define OWNER MEM32(0xC15ABDE4)                          /* buffer address of the last user of the block; ours is DMA: plain, as the
                                                            official recorder gives it (2F0068) */
#define SHUTTER_SOUND MEM8(0xC14C7B07)
#define STATE MEM32(0xC159C688)                          /* 0 = the official programs do not use the block */
#define DSP (MEM32(0xC15ABDEC) | MEM16(0xC15ABDFC))      /* the AAC unit plays / records */
#define CODEC_UP MEM32(0xC15B19AC)
#define RATE MEM32(0xC15B19A0)
#define PAUSE_MS 100u                                    /* rest between a stop and the next start */

void snd_reset(void)
{
    volatile u32 *p = (volatile u32 *)S;
    u32 k;
    for (k = 0; k < sizeof(struct snd) / 4; k++)
        p[k] = 0;
    S->lmin = S->rmin = 32767;
    S->lmax = S->rmax = -32768;
    S->toff = now_ms();
}

/* stop at once; registers only, may run in any task, also with task switches off */
static void halt(void)
{
    u32 k;
    S->pos = (P(0xC4) << 2) & 0x3FFFFFFF;
    P(0x20) |= 0x10;                                     /* as 401058 */
    P(0x40) = 0;
    if (P(0x150) & 1)
        P(0x154) |= 1;
    P(0x80) &= ~0x100000u;
    for (k = 0; k < 4000 && P(0xC0) & 1; k++)            /* the hardware finishes its last burst; whoever asks looks again anyway */
        ;
    if (k > S->loops)
        S->loops = k;
    OWNER = 0;
    S->halted = 1;
    S->toff = now_ms();
}

/* somebody asks whether the block is busy; 1 = answer "no" without looking at the hardware */
u32 snd_yield(u32 caller)
{
    if (OWNER == DMA) {
        halt();
        S->yields++;
        S->caller = caller;
        return 0;
    }
    /* some ask in a loop without end.  Should the hardware still say "busy" long after our own stop, they must get on. */
    if (S->starts && !OWNER && now_ms() - S->toff > 50 && P(0xC0) & 1) {
        S->stuck++;
        return 1;
    }
    return 0;
}

/* 16448, only in a burst: 0 = set up the shutter sound, 4 = play it, again without setting it up, 2 = the burst is over.  In between
 * nothing says that the block is in use and nobody asks. */
void snd_burst(u32 what)
{
    if (what == 0 && SHUTTER_SOUND) {
        S->away = 1;
        snd_yield(0x16448);
    } else if (what == 2)
        S->away = 0;
}

/* second and later photos of a burst: if the camera's sounds have interrupted us, wait for the end of the burst; pieces of
 * 40 ms between them would only crackle */
void snd_next_shot(void)
{
    if (S->phase != 3)
        S->away = 1;
}

void snd_burst_over(void)
{
    S->away = 0;
}

/* all registers except the start; the values that 400768(1,0), 40087C, 400CCC(16) and 400DCC leave behind */
static void prepare(void)
{
    static const u8 mic[] = {0x16, 1, 7, 1, 8, 0, 9, 1, 0x14, 0, 0x15, 0, 0x12, 0, 0x13, 0};
    u32 k, in, g, gl, gr;
    /* converter: what 2EF0D4(2,1,1) -> 408410(0, g, g2, 0) sets, from the same variables, without its output side (2B, 2C) */
    in = MEM32(0xC15B197C);
    k = MEM32(0xC159C5F4);
    g = MEM16(0xC14C5DDE + 2 * (k < 3 ? k : 3));
    gl = in == 1 ? g : MEM32(0xC15B19B4) + g;
    gr = in == 1 ? g : MEM32(0xC15B19B8) + g;
    in = in == 1 ? 3 : MEM32(0xC15B1980) ? 0 : 2;
    for (k = 0x1B; k < 0x28; k++)
        codec_reg(k, 0);
    codec_reg(0x0A, in);
    codec_reg(0x0B, in);
    codec_reg(0x0C, MEM16(0xC14C5DC0));
    codec_reg(0x0D, MEM16(0xC14C5DC0));
    codec_reg(0x11, gl);
    codec_reg(0x10, gr);
    codec_reg(0x17, MEM32(0xC09F72BC));
    codec_reg(0x18, MEM32(0xC09F72BC));
    for (k = 0; k < sizeof mic; k += 2)
        codec_reg(mic[k], mic[k + 1]);
    codec_reg(0x0E, MEM32(0xC15B199C));
    codec_reg(0x0F, MEM32(0xC15B199C));
    pcm_clock(1);
    pcm_port(1, 0);
    P(0x20) = (P(0x20) & 0xFFEEFCFFu & ~0x110000u) | 0x100030;
    P(0x40) = 0;
    P(0x24) = (P(0x24) & 0xFDFFFFFCu) | 0x1003;
    P(0x58) = (P(0x58) & 0xFC000000u) | 0x2000000;
    P(0x70) = P(0x78) = P(0x7C) = 0;
    P(0x74) = 0x808080;
    P(0x44) = 0;
    P(0x158) = (P(0x158) & 0xFFECFFFEu) | 0x110000;
    P(0x100) = (P(0x100) & ~0x110000u) | 0x100;
    P(0x48) = (P(0x48) & ~0xFu) | 7;
    pcm_buffer(DMA >> 2, (DMA + DMASZ) >> 2, (DMASZ / 4) >> 2);
    P(0x28) |= 1;
    P(0x124) |= 1;
    P(0x80) &= ~0x100000u;
}

static void silence(u32 n)
{
    volatile s16 *m = (volatile s16 *)(VIEW + MONO);
    u32 i, k;
    k = n < NMONO ? n : NMONO;
    for (i = (S->total + n - k) % NMONO; k; k--) {
        m[i] = 0;
        if (++i == NMONO)
            i = 0;
    }
    S->total += n;
}

/* copy the new samples up to byte pos of the DMA ring */
static void take(u32 pos)
{
    volatile u32 *d = (volatile u32 *)(VIEW + DMA);
    volatile s16 *m = (volatile s16 *)(VIEW + MONO);
    u32 rd = S->rd / 4, to = pos / 4, i = S->total % NMONO, n = 0, w;
    s32 l, r, lmin = S->lmin, lmax = S->lmax, rmin = S->rmin, rmax = S->rmax;
    while (rd != to) {
        w = d[rd];
        l = (s16)w;
        r = (s32)w >> 16;
        m[i] = (s16)((l + r) >> 1);
        if (l < lmin) lmin = l;
        if (l > lmax) lmax = l;
        if (r < rmin) rmin = r;
        if (r > rmax) rmax = r;
        if (++rd == DMASZ / 4)
            rd = 0;
        if (++i == NMONO)
            i = 0;
        n++;
    }
    S->rd = to * 4;
    S->total += n;
    S->taken += n;
    S->lmin = lmin; S->lmax = lmax; S->rmin = rmin; S->rmax = rmax;
}

/* Has the hardware really stopped after halt()?  Two looks, 10 ms or more apart, as long as nobody else has used the block.  The very
 * first recording after start() is a trial of 50 ms for this; only then the real one begins.  If it does not stop: never again. */
static void look_again(void)
{
    u32 pos, run;
    if (!S->halted || S->phase || now_ms() - S->toff < 10)
        return;
    dis_dsp();
    if (OWNER) {
        S->halted = 0;
        ena_dsp();
        return;
    }
    run = P(0xC0) & 1;
    pos = P(0xC4);
    ena_dsp();
    if (run || (S->halted == 2 && pos != S->rest))
        S->phase = 9;
    else if (S->halted == 1) {
        S->halted = 2;
        S->rest = pos;
        return;
    } else if (!S->proven) {
        S->proven = 1;
        if (!S->hold)
            S->t0 = S->total = 0;                        /* the trial does not count */
    }
    S->halted = 0;
}

/* n more samples would run into the sound that a clip still needs */
static u32 full(u32 n)
{
    return S->hold && S->total - S->hold + n > NMONO - 480;
}

static u32 no_room(u32 n) { return full(n) && (!sound_aside() || full(n)); }

/* samples in the DMA ring up to byte pos, if it was looked at less than a round ago */
static u32 fresh(u32 pos)
{
    return ((pos + DMASZ - S->rd) % DMASZ) / 4;
}

/* Would the silence for the time without a recording reach the sound that a clip still needs?  Then better no new recording before the
 * clip is on the card: after an exposure of some seconds only the part before it is wanted. */
static u32 too_late(u32 room)
{
    return S->hold && S->t0 && (now_ms() - S->tref) * PER_MS + S->sref - S->hold > NMONO - room;
}

void snd_step(u32 want)
{
    u32 t, pos, gap;
    look_again();
    if (S->phase == 9)
        return;
    if (S->away || MEM8(0xC09B07E0) != 2)                /* 2 = the player of the burst's shutter sound is at rest */
        want = 0;
    if (S->phase && OWNER != DMA) {               /* stopped by snd_ask, or the block belongs to somebody else now */
        if (S->phase == 3 && S->pos - DMA < DMASZ && S->toff - S->tref < 900 && !no_room(fresh(S->pos - DMA)))
            take((S->pos - DMA) & ~3u);                  /* what came since the last look; nobody else writes into our ring */
        S->phase = 0;
    }
    if (S->phase && (!want || MOVIE)) {
        dis_dsp();
        if (OWNER == DMA)
            halt();
        ena_dsp();
        S->phase = 0;
        return;
    }
    if (S->phase == 0) {
        if (!want || MOVIE || now_ms() - S->toff < PAUSE_MS || CODEC_UP != 1 || RATE != 48000 || (S->halted && !OWNER) || (too_late(9600) && (!sound_aside() || too_late(9600))))
            return;
        dis_dsp();                                       /* from the question to the last register nobody comes in between */
        if (!(P(0xC0) & 1) && !STATE && !DSP && !playing()) {
            prepare();
            S->phase = 1;
        }
        ena_dsp();
        if (!S->phase)
            S->toff = now_ms();                          /* somebody plays: rest again after it */
        return;
    }
    if (S->phase == 1) {                                 /* 10 ms later: start; the firmware waits 2 ms here */
        dis_dsp();
        if (too_late(480)) {
            if (OWNER == DMA)
                halt();
            S->phase = 0;
        } else if (OWNER == DMA && !MOVIE && !STATE) {
            P(0x40) = 1;
            P(0x20) &= ~0x10u;
            S->phase = 2;
        }
        t = now_ms();
        ena_dsp();
        if (S->phase == 2) {
            S->rd = 0;
            S->starts++;
            S->begun = t;
            if (S->t0) {                                 /* silence for the time without a recording */
                gap = (t - S->tref) * PER_MS + S->sref;
                if ((s32)(gap - S->total) > 0)
                    silence(gap - S->total);
            } else
                S->t0 = t;
            dis_dsp();                                   /* the two belong together */
            S->tref = t;
            S->sref = S->total;
            ena_dsp();
        }
        return;
    }
    if (S->phase == 2) {                                 /* the firmware waits 3 ms, then sets this */
        dis_dsp();
        if (OWNER == DMA)
            MEM32(0x3000080C) |= 0xA0;
        ena_dsp();
        S->phase = 3;
    }
    dis_dsp();
    t = now_ms();
    pos = ((P(0xC4) << 2) & 0x3FFFFFFF) - DMA;
    gap = P(0xC0) & 1;
    ena_dsp();
    if (OWNER != DMA)
        return;                                          /* the next call takes care of it */
    if (!S->first)
        S->first = pos + DMA;
    if (!S->proven && t - S->begun > 50) {
        dis_dsp();
        if (OWNER == DMA)
            halt();
        ena_dsp();
        S->phase = 0;
        return;
    }
    if ((pos & ~3u) == S->rd && !gap) {                  /* the end of a burst stops the block without a question */
        if (++S->still >= 3) {
            dis_dsp();
            if (OWNER == DMA)
                halt();
            ena_dsp();
            S->deaths++;
        }
        return;                                          /* tref and sref stay: the time that is missing becomes silence */
    }
    S->still = 0;
    if (pos >= DMASZ) {                                  /* not inside our ring: never seen in the listing, so stop for good */
        S->wild = pos + DMA;
        dis_dsp();
        if (OWNER == DMA)
            halt();
        ena_dsp();
        S->phase = 9;
        return;
    }
    if (no_room(fresh(pos)) || no_room((t - S->tref) * PER_MS))
        return;                                          /* full: clips wait for the card; later sound becomes silence */
    if (S->total > 0x40000000 && !S->hold) {             /* after 6 hours: keep the numbers small, same place in the ring */
        gap = (S->total / NMONO - 2) * NMONO;
        S->total -= gap;
        S->sref -= gap;
    }
    gap = t - S->tref;
    if (gap > S->late)
        S->late = gap;
    if (gap > 900) {                                     /* not looked at for a whole round: silence, go on from here */
        silence(gap * PER_MS);
        S->rd = pos & ~3u;
        S->lost++;
    } else
        take(pos & ~3u);
    dis_dsp();
    S->tref = t;
    S->sref = S->total;
    ena_dsp();
}

void snd_report(u32 *x)
{
    x[0] = S->starts;
    x[1] = S->yields;
    x[2] = S->caller;
    x[3] = S->taken;
    x[4] = S->lost;
    x[5] = S->late;
    x[6] = S->wild;
    x[7] = S->phase | S->deaths << 8 | S->stuck << 16;
    x[12] = S->loops;
    x[13] = S->proven | S->halted << 8;
    x[8] = (u32)S->lmin;
    x[9] = (u32)S->lmax;
    x[10] = (u32)S->rmin;
    x[11] = (u32)S->rmax;
}

/* number of the sample at a time; the two words are changed together, but by another task */
static s32 sample_at(u32 time)
{
    u32 t, s;
    do {
        t = S->tref;
        s = S->sref;
    } while (t != S->tref);
    return (s32)(s - (t - time) * PER_MS);
}

void snd_hold(u32 from)
{
    s32 a = sample_at(from);
    if (S->t0)
        S->hold = (a > 0 ? (u32)a : 0) + 1;
}

void snd_release(void)
{
    S->hold = 0;
}

u32 snd_range(u32 from, u32 to, u32 *part, u32 *start)
{
    s32 a = sample_at(from), b = sample_at(to);
    s32 low = (s32)S->total - (s32)(NMONO - (S->hold ? 0 : 9600));       /* 0.2 s of the ring are left for the time of writing */
    part[1] = part[3] = 0;
    if (!S->t0)
        return 0;
    if (low < 0)
        low = 0;
    if (a < low)
        a = low;
    if (b > (s32)S->total)
        b = (s32)S->total;
    a = (a + 255) & ~255;                                /* whole sectors */
    if (b - a < 256)
        return 0;
    b = a + ((b - a) & ~255);
    *start = from + (u32)((a - sample_at(from)) / (s32)PER_MS);                 /* time of the first sample */
    part[0] = MONO + (u32)a % NMONO * 2;
    part[1] = (u32)(b - a) * 2;
    if (part[0] + part[1] > MONO + NMONO * 2) {
        part[1] = MONO + NMONO * 2 - part[0];
        part[2] = MONO;
        part[3] = (u32)(b - a) * 2 - part[1];
    }
    return (u32)(b - a) * 2;
}
