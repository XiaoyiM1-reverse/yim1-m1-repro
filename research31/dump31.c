/* Pure-3.1 Flash partition probe and backup to \DUMP\ on the SD card, with \DUMP\PROBE.LOG.
 * Strictly read-only NAND access via 3.1-cn firmware block layer:
 *   blk_read = 0x003121E0, blk_size = 0x00312228
 *   PTBL_MEM = 0x41574840, SLOTS_MEM = 0x41574740 (3.1 -12), FW_VER_MEM = 0x00834678 (3.1 +4)
 * Never calls any flash write or erase function.
 */
#include <stdint.h>

typedef uint8_t  u8;
typedef uint32_t u32;
typedef int32_t  s32;

#define MEM8(a)       (*(volatile u8 *)(a))
#define MEM32(a)      (*(volatile u32 *)(a))
#define NOINLINE      __attribute__((noinline))

#define DUMP_BUF      0x41B34000u
#define DUMP_BUF_SECS 64u
#define LOG_BUF       0x41B3C000u
#define LOG_MAX       0x4000u
#define PTBL_MEM      0x41574840u
#define FW_VER_MEM    0x00834678u   /* 3.1-cn (+4 vs 3.2 0x00834674) */
#define BATTERY       MEM32(0xC14010C4u)
#define CARD_READY    0xC14010D0u
#define FREE_KB       MEM32(0xC14010E4u)
#define DUMP_KB       0x20000u      /* 128 MB free space required */
#define SLICE_CHUNKS  8u

enum { DUMP_IDLE = 0, DUMP_BUSY = 1, DUMP_DONE = 2, DUMP_FAIL = 3, DUMP_STOPPED = 4 };
enum { DUMP_FINE = 0, DUMP_NOCARD = 1, DUMP_NOBAT = 4, DUMP_NOROOM = 6 };

struct dump31_st {
    volatile u32 state, done, total, ok, bad, sec_done, sec_total, stop, kick;
};

extern s32 blk_read(u32 drive, u32 sector, void *buf, u32 count, u32 *err2);
extern s32 blk_size(u32 drive, u32 *sectors, u32 *err2);
extern s32 whole_file(char *path, const void *data, u32 n);
extern s32 file_open(u32 *handle, const char *path, u32 mode);
extern s32 file_close(u32 *handle);
extern s32 file_seek(u32 *handle, u32 mode, u32 *result);
extern s32 api_write(u32 *handle, const void *data, u32 n, u32 *result);
extern s32 file_job(void (*f)(u32 *), const u32 *data, u32 n);
extern s32 card_state(void);
extern u32 now_ms(void);
extern void dly_tsk(u32 ms);
extern void dev_log_line(const char *tag, const char *msg, int urgent);

struct dump31_st dump31;

static const u8 p_drv[16] = {
    0x00, 0x64, 0x66, 0x67, 0x68, 0x6C, 0x76, 0x77,
    0x78, 0x71, 0x72, 0x73, 0x6B, 0x75, 0x74, 0x69,
};
static const char *const p_name[16] = {
    "PTBL", "IPL", "BOOT", "CAMADJ", "CAMDEF", "USER", "DATA1", "DATA2",
    "DATA3", "ARM926_1", "ARM926_2", "ARM9", "DEBUG", "DATA0", "FIRM2", "FIRM",
};

static u32 phase, log_len, p_idx, p_secs, p_lba, p_ok, p_bad, fh_open, fh[4];

static NOINLINE void lc(char c) {
    if (log_len < LOG_MAX - 1u) ((volatile char *)LOG_BUF)[log_len++] = c;
}
static NOINLINE void ls(const char *s) { while (*s) lc(*s++); }
static NOINLINE void lh(u32 v, u32 d) {
    static const char hx[] = "0123456789ABCDEF";
    while (d--) lc(hx[(v >> (d * 4u)) & 0xFu]);
}
static NOINLINE void lkh(const char *k, u32 v, u32 d) { ls(k); lh(v, d); }
static NOINLINE s32 lflush(void) {
    char path[16] = "\\DUMP\\PROBE.LOG";
    ((volatile char *)LOG_BUF)[log_len] = 0;
    return whole_file(path, (const void *)LOG_BUF, log_len);
}
static NOINLINE void mkpath(char *o, const char *name) {
    const char *d = "\\DUMP\\", *e = ".BIN";
    u32 i = 0, j = 0;
    while (d[j]) o[i++] = d[j++];
    j = 0; while (name[j] && i < 24u) o[i++] = name[j++];
    j = 0; while (e[j]) o[i++] = e[j++];
    o[i] = 0;
}

void dump31_step(u32 *unused);
static NOINLINE void repost(void) { u32 d = 0; dly_tsk(2); file_job(dump31_step, &d, 4); }

u32 dump31_refused(void) {
    if (card_state() != 1 || MEM32(CARD_READY) != 1) return DUMP_NOCARD;
    if (BATTERY < 20u) return DUMP_NOBAT;
    if (FREE_KB < DUMP_KB) return DUMP_NOROOM;
    return DUMP_FINE;
}
void dump31_start(void) {
    u32 d = 0;
    if (dump31.state == DUMP_BUSY) return;
    dump31.done = dump31.ok = dump31.bad = dump31.sec_done = dump31.sec_total = dump31.stop = dump31.kick = 0;
    dump31.total = 16u; dump31.state = DUMP_BUSY;
    phase = 0; p_idx = 0; p_lba = 0; fh_open = 0; log_len = 0;
    file_job(dump31_step, &d, 4);
}
void dump31_stop(void) { if (dump31.state == DUMP_BUSY) dump31.stop = 1u; }
void dump31_tick(void) {
    u32 d = 0;
    if (dump31.state == DUMP_BUSY && dump31.kick) { dump31.kick = 0; file_job(dump31_step, &d, 4); }
}

static NOINLINE void abort_dump(const char *why) {
    if (fh_open) { file_close(fh); fh_open = 0; }
    dev_log_line("DUMP", why, 1);
    ls(why); lkh(" ok=", dump31.ok, 2u); lkh(" bad=", dump31.bad, 2u); ls("\r\n");
    lflush();
    phase = 2u;
    dump31.state = dump31.stop ? DUMP_STOPPED : (why[0] == 'O' ? DUMP_DONE : DUMP_FAIL);
}

static NOINLINE void probe_init(void) {
    u32 i, sec, err[2], total_sec = 8u;
    if (dump31.stop) { dump31.state = DUMP_STOPPED; return; }
    if (dump31_refused() != 0u) { dump31.state = DUMP_FAIL; return; }
    log_len = 0;
    ls("[31L1 DUMP]\r\n");
    for (i = 1u; i < 16u; i++) {
        sec = 0; err[0] = err[1] = 0;
        if (blk_size(p_drv[i], &sec, err) == 0) total_sec += sec;
    }
    dump31.sec_total = total_sec ? total_sec : 1u;
    if (lflush() != 1) { dump31.state = DUMP_FAIL; return; }
    p_idx = 0; phase = 1u;
    repost();
}

void dump31_step(u32 *unused) {
    u32 chunks = 0; (void)unused;
    if (dump31.state != DUMP_BUSY) return;
    if (phase == 0) { probe_init(); return; }
    if (phase != 1u) return;

    while (chunks < SLICE_CHUNKS) {
        char path[32]; u32 i, n, err[2], res[2];
        if (dump31.stop) { abort_dump("STOP"); return; }
        if (card_state() != 1 || MEM32(CARD_READY) != 1) { abort_dump("NOCARD"); return; }
        if (p_idx >= 16u) { abort_dump(dump31.ok > 0u ? "OK" : "FAIL"); return; }

        if (p_idx == 0) {
            volatile u8 *dst = (volatile u8 *)DUMP_BUF;
            const volatile u8 *src = (const volatile u8 *)PTBL_MEM;
            for (i = 0; i < 4096u; i++) dst[i] = src[i];
            mkpath(path, p_name[0]);
            if (whole_file(path, (const void *)DUMP_BUF, 4096u) != 1) { abort_dump("SDWR"); return; }
            ls("PTBL OK\r\n"); lflush();
            dump31.ok++; dump31.done++; dump31.sec_done += 8u; p_idx = 1u; chunks++; continue;
        }
        if (p_lba == 0) {
            u32 sec = 0; p_ok = p_bad = 0; err[0] = err[1] = 0;
            if (blk_size(p_drv[p_idx], &sec, err) != 0 || sec == 0) {
                ls(p_name[p_idx]); ls(" SKIP\r\n");
                dump31.bad++; dump31.done++; p_idx++; chunks++; continue;
            }
            p_secs = sec;
        }
        n = p_secs - p_lba; if (n > DUMP_BUF_SECS) n = DUMP_BUF_SECS;
        err[0] = err[1] = 0;
        if (blk_read(p_drv[p_idx], p_lba, (void *)DUMP_BUF, n, err) != 0) {
            u32 s, cok = 0;
            for (s = 0; s < n; s++) {
                u32 e1[2] = {0, 0};
                if (blk_read(p_drv[p_idx], p_lba + s, (void *)(DUMP_BUF + s * 512u), 1u, e1) == 0) { p_ok++; cok++; }
                else {
                    volatile u8 *sp = (volatile u8 *)(DUMP_BUF + s * 512u);
                    for (i = 0; i < 512u; i++) sp[i] = 0xFFu;
                    p_bad++;
                }
            }
            if (p_lba == 0 && cok == 0) {
                ls(p_name[p_idx]); ls(" DENY\r\n"); lflush();
                dump31.bad++; dump31.done++; dump31.sec_done += p_secs; p_lba = 0; p_idx++; chunks++; continue;
            }
        } else p_ok += n;

        if (p_lba == 0) {
            mkpath(path, p_name[p_idx]);
            if (whole_file(path, (const void *)DUMP_BUF, n * 512u) != 1) { abort_dump("SDWR0"); return; }
            if (n < p_secs) {
                u32 sres = 0u;
                fh[0] = fh[1] = fh[2] = fh[3] = 0;
                if (file_open(fh, path, 3u) != 0) { abort_dump("SDOP"); return; }
                fh[1] = n * 512u; fh[2] = 0u;
                file_seek(fh, 0u, &sres);
                fh_open = 1u;
            }
        } else {
            res[0] = res[1] = 0;
            api_write(fh, (const void *)DUMP_BUF, n * 512u, res);
            if ((res[0] & 9u) || fh[3] != n * 512u) { abort_dump("SDWR1"); return; }
        }
        p_lba += n; dump31.sec_done += n; chunks++;
        if (p_lba >= p_secs) {
            if (fh_open) { file_close(fh); fh_open = 0; }
            ls(p_name[p_idx]); lkh(" ", p_secs, 6u); lkh(" b=", p_bad, 4u); ls("\r\n");
            if (p_bad == 0) dump31.ok++; else dump31.bad++;
            dump31.done++; p_lba = 0; p_idx++;
            if (p_idx <= 5u) lflush();
        }
    }
    repost();
}
