typedef unsigned int u32;
typedef int s32;
typedef unsigned char u8;

#define MEM32(a)        (*(volatile u32 *)(a))
#define MEM8(a)         (*(volatile u8 *)(a))

#define PLUS            0xC15DA000u
#define PLUSMAX         0x000FD000u
#define PLUS_MARK       0x4C50314Du     /* "M1PL" */
#define PLUS_FOR        0x314C3133u     /* "31L1" */
#define PLUS_F3_TAG     0x33662D33u     /* "3-f3" */

#define HOOK_VA         0x00026288u
#define HOOK_UNCACHED   0x40026288u
#define HOOK_ORIG_INSN  0xEB0B7CD8u     /* bl #0x3055f0 */

#define SD_READY_1      0xC14010CCu
#define SD_READY_2      0xC14010D0u
#define SYS_READY       0xC1409898u
#define OSD_SUPPRESS    0xC09C1C55u

extern s32 work_post(void (*fn)(u32 *), void *arg, u32 len);
extern s32 file_open(u32 *h, const char *path, u32 mode);
extern u32 file_size(u32 *h);
extern s32 file_read(u32 *h, void *dst, u32 n);
extern void file_close(u32 *h);
extern void dcache_clean(u32 lo, u32 hi);
extern void dcache_drop(u32 lo, u32 hi);
extern void icache_flush(void);

static volatile u32 posted;     /* 0xC14C21DC */
static volatile u32 loaded;     /* 0xC14C21E0 */

void hook_tick(void);
void plus_load(u32 *unused);

__attribute__((section(".text.entry"), naked))
void loader_v(void)
{
    __asm__ volatile(
        "push {r0, r1, r2, r3, ip, lr}\n"
        "mrs r2, apsr\n"
        "push {r2, r3}\n"
        "bl hook_tick\n"
        "pop {r2, r3}\n"
        "msr apsr_nzcvq, r2\n"
        "pop {r0, r1, r2, r3, ip, lr}\n"
        "b orig_262d4\n"
    );
}

__attribute__((noinline))
static int ready(void)
{
    return MEM32(SD_READY_2) == 1u
        && MEM32(SD_READY_1) == 1u
        && MEM32(SYS_READY) == 1u
        && MEM8(OSD_SUPPRESS) == 0u;
}

/* RAM experiment. Low byte: attempt 1..3, next byte: wait ticks.
 * Bit 31 owns the single queued/running job; 4 is terminal for this mount. */
#define BUSY31 0x80000000u
static void retry31(void) {
    u32 count = posted & 255u;
    posted = count < 3u ? (count | (32u << 8)) : 4u;
}
void hook_tick(void) {
    u32 arg = 0u, state = posted;
    if (loaded || (state & BUSY31)) return;
    if (MEM32(SD_READY_1) != 1u) { posted = 0u; return; }
    if (!ready() || state == 4u) return;
    if (state >= 256u) { posted = state - 256u; return; }
    if (state >= 3u) return;
    posted = BUSY31 | (state + 1u);
    if (work_post(plus_load, &arg, 4u) != 0) retry31();
}

void plus_load(u32 *unused)
{
    volatile u32 *p = (volatile u32 *)(PLUS - 0x80000000u);
    u32 h[4];
    u32 n, k, sum = 0u;
    s32 bad;
    (void)unused;

    if (loaded || !(posted & BUSY31)) return;
    if (!ready()) { retry31(); return; }

    h[0] = h[1] = h[2] = h[3] = 0u;
    if (file_open(h, "\\M1PLUS.BIN", 0u) != 0) { retry31(); return; }

    n = file_size(h);
    if (n < 64u || n > PLUSMAX || (n & 3u) != 0u) {
        file_close(h);
        posted = 4u; return;
    }

    dcache_clean(PLUS, PLUS + n - 1u);
    bad = file_read(h, (void *)p, n);
    file_close(h);
    if (bad || h[3] != n) { retry31(); return; }

    if (p[0] != PLUS_MARK || p[1] != 1u || p[2] != n || p[3] != PLUS
        || p[4] < PLUS + 32u || p[4] >= PLUS + n || (p[4] & 3u) != 0u
        || p[6] != PLUS_FOR)
        { posted = 4u; return; }

    if (MEM32(((p[4] - 4u) & 0x1FFFFFFFu) | 0x40000000u) != PLUS_F3_TAG)
        { posted = 4u; return; }

    for (k = 0u; k < n / 4u; k++)
        sum += p[k];
    if (sum != 0u)
        { posted = 4u; return; }

    loaded = 1u;
    posted = 4u;
    MEM32(HOOK_UNCACHED) = HOOK_ORIG_INSN;
    dcache_drop(HOOK_VA, HOOK_VA + 3u);
    dcache_drop(PLUS, PLUS + n - 1u);
    icache_flush();
    ((void (*)(void))p[4])();
}
