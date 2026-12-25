/* Flash partition probe and backup to \DUMP\ on the SD card, with \DUMP\PROBE.LOG.
 *
 * Uses the firmware's own read-only block device layer (0x312280 size, 0x312238 read)
 * and reads the already-loaded partition table at 0x41574840 and parsed slot table at 0x4157474C.
 * NEVER calls any flash write or erase function, and never calls ioctl 0x2082 (which writes).
 *
 * Buffers live in unused DRAM between the stacks and filter.c's workspace (0xC1B40000):
 *   0x41B34000..0x41B3BFFF  32 KiB non-cached NAND read buffer (64 sectors)
 *   0x41B3C000..0x41B3FFFF  16 KiB non-cached PROBE.LOG buffer
 *
 * Runs sliced inside the camera's worker task (file_job), at most 8 chunks (256 KiB) per slice. */
#include "xh.h"

#define DUMP_BUF      0x41B34000u
#define DUMP_BUF_SECS 64u
#define DUMP_BUF_SIZE (DUMP_BUF_SECS * 512u)
#define LOG_BUF       0x41B3C000u
#define LOG_MAX       0x4000u
#define PTBL_MEM      0x41574840u
#define SLOTS_MEM     0x4157474Cu
#define FW_VER_MEM    0x00834674u
#define NAND_BLK_PG   0x414C7602u
#define NAND_TOT_SEC  (0x414DE480u + 0x94Cu)
#define BATTERY       MEM32(0xC14010C4)
#define FREE_KB       MEM32(0xC14010E4)
#define SLICE_CHUNKS  8u
#define MAX_ERR_LOGS  4u

extern s32 blk_read(u32 drive, u32 sector, void *buf, u32 count, u32 *err2);
extern s32 blk_size(u32 drive, u32 *sectors, u32 *err2);
extern s32 whole_file(char *path, const void *data, u32 n);
extern u32 clock_now(void);

struct dump dump;

struct part_def {
    const char *name;
    const char *file;
    u8 drv;
};

static const struct part_def parts[16] = {
    {"PTBL",     "PTBL.BIN",     0x00},
    {"IPL",      "IPL.BIN",      0x64},
    {"BOOT",     "BOOT.BIN",     0x66},
    {"CAMADJ",   "CAMADJ.BIN",   0x67},
    {"CAMDEF",   "CAMDEF.BIN",   0x68},
    {"USER",     "USER.BIN",     0x6C},
    {"DATA1",    "DATA1.BIN",    0x76},
    {"DATA2",    "DATA2.BIN",    0x77},
    {"DATA3",    "DATA3.BIN",    0x78},
    {"ARM926_1", "ARM926_1.BIN", 0x71},
    {"ARM926_2", "ARM926_2.BIN", 0x72},
    {"ARM9",     "ARM9.BIN",     0x73},
    {"DEBUG",    "DEBUG.BIN",    0x6B},
    {"DATA0",    "DATA0.BIN",    0x75},
    {"FIRM2",    "FIRM2.BIN",    0x74},
    {"FIRM",     "FIRM.BIN",     0x69},
};

/* Worker-task-private state (all zero-initialized in .bss). */
static u32 phase;          /* 0 = init & probe, 1 = exporting partitions, 2 = done */
static u32 log_len;
static u32 start_ms;
static u32 p_idx;
static u32 p_secs;
static u32 p_lba;
static u32 p_ok;
static u32 p_bad;
static u32 p_sum;
static u32 p_fnv;
static u32 p_all_ff;
static u32 p_all_00;
static u32 p_err_cnt;
static u32 p_t0;
static u32 fh_open;
static u32 fh[4];
static u8  p_head[16];

/* -------------------------------------------------------------------- log helpers */
static void log_ch(char c)
{
    if (log_len < LOG_MAX - 1u)
        ((volatile char *)LOG_BUF)[log_len++] = c;
}

static void log_str(const char *s)
{
    while (*s)
        log_ch(*s++);
}

static void log_nl(void)
{
    log_ch('\r');
    log_ch('\n');
}

static void log_hex(u32 v, u32 digits)
{
    static const char hx[] = "0123456789ABCDEF";
    u32 i;
    for (i = 0; i < digits; i++) {
        u32 sh = (digits - 1u - i) * 4u;
        log_ch(hx[(v >> sh) & 0xFu]);
    }
}

static void log_dec(u32 v)
{
    char tmp[12];
    u32 n = 0;
    if (!v) {
        log_ch('0');
        return;
    }
    while (v) {
        u32 q = div32(v, 10u);
        tmp[n++] = (char)('0' + (v - q * 10u));
        v = q;
    }
    while (n)
        log_ch(tmp[--n]);
}

static void log_sdec(s32 v)
{
    if (v < 0) {
        log_ch('-');
        log_dec((u32)(0u - (u32)v));
    } else {
        log_dec((u32)v);
    }
}

static void log_head16(const u8 *p)
{
    u32 i;
    for (i = 0; i < 16u; i++) {
        log_hex(p[i], 2u);
        if (i != 15u)
            log_ch(' ');
    }
}

static s32 log_flush(void)
{
    char path[20];
    const char *src = "\\DUMP\\PROBE.LOG";
    u32 i;
    for (i = 0; src[i]; i++)
        path[i] = src[i];
    path[i] = 0;
    ((volatile char *)LOG_BUF)[log_len] = 0;
    return whole_file(path, (const void *)LOG_BUF, log_len);
}

static void make_path(char *out, const char *name)
{
    const char *dir = "\\DUMP\\";
    u32 i = 0, j = 0;
    while (dir[i])
        out[i] = dir[i], i++;
    while (name[j] && i < 30u)
        out[i++] = name[j++];
    out[i] = 0;
}

static void close_part_file(void)
{
    if (fh_open) {
        file_close(fh);
        fh_open = 0;
    }
}

static void zero_fh(void)
{
    fh[0] = fh[1] = fh[2] = fh[3] = 0;
}

static void reset_part_stats(void)
{
    u32 i;
    p_secs = p_lba = p_ok = p_bad = p_sum = p_err_cnt = 0;
    p_fnv = 0x811C9DC5u;
    p_all_ff = p_all_00 = 1u;
    p_t0 = now_ms();
    for (i = 0; i < 16u; i++)
        p_head[i] = 0;
}

static void hash_buf(const u8 *p, u32 n)
{
    u32 i, s = p_sum, f = p_fnv, ff = p_all_ff, zz = p_all_00;
    for (i = 0; i < n; i++) {
        u8 b = p[i];
        s += b;
        f = (f ^ b) * 0x01000193u;
        if (b != 0xFFu)
            ff = 0;
        if (b != 0u)
            zz = 0;
    }
    p_sum = s;
    p_fnv = f;
    p_all_ff = ff;
    p_all_00 = zz;
}

static void repost(void)
{
    u32 d = 0;
    dly_tsk(2);
    file_job(dump_step, &d, 4);
}

/* -------------------------------------------------------------------- public API */
u32 dump_refused(void)
{
    if (card_state() != 1 || MEM32(CARD_READY) != 1)
        return DUMP_NOCARD;
    if (MOVIE || panorama())
        return DUMP_NOMODE;
    if (net_active() || ap_state())
        return DUMP_NOWIFI;
    if (BATTERY < 50u)
        return DUMP_NOBAT;
    if (!photos_rest() || roll_owed())
        return DUMP_NOREST;
    if (FREE_KB < DUMP_KB)
        return DUMP_NOROOM;
    return DUMP_FINE;
}

void dump_start(void)
{
    u32 d = 0;
    dump.done = dump.ok = dump.bad = dump.sec_done = dump.sec_total = dump.stop = dump.kick = 0;
    dump.total = 16u;
    dump.state = DUMP_BUSY;
    phase = 0;
    p_idx = 0;
    fh_open = 0;
    log_len = 0;
    file_job(dump_step, &d, 4);
}

void dump_tick(u32 restarted)
{
    u32 d = 0;
    if (restarted) {
        fh_open = 0;
        phase = 0;
        dump.stop = dump.kick = 0;
        if (dump.state == DUMP_BUSY)
            dump.state = DUMP_IDLE;
        return;
    }
    if (dump.state == DUMP_BUSY && dump.kick) {
        dump.kick = 0;
        file_job(dump_step, &d, 4);
    }
}

/* -------------------------------------------------------------------- probe phase */
static void probe_init(void)
{
    u32 k, i, drv, sec, err[2], total_sec = 0;
    const volatile u8 *ver = (const volatile u8 *)FW_VER_MEM;
    const volatile u32 *pt = (const volatile u32 *)PTBL_MEM;
    const volatile u32 *sl = (const volatile u32 *)SLOTS_MEM;
    const volatile u8 *buf = (const volatile u8 *)DUMP_BUF;
    u32 count;

    for (k = 0; k < 200u && !(photos_rest() && recorder_rests()) && !dump.stop; k++)
        dly_tsk(10);
    if (dump.stop) {
        dump.state = DUMP_STOPPED;
        return;
    }
    if (card_state() != 1 || MEM32(CARD_READY) != 1 || FREE_KB < DUMP_KB) {
        dump.state = DUMP_FAIL;
        return;
    }

    log_len = 0;
    start_ms = now_ms();

    log_str("[ENV]"); log_nl();
    log_str("fw_ver=");
    for (i = 0; i < 16u; i++) {
        u8 c = ver[i];
        if (!c)
            break;
        log_ch((c >= 32u && c < 127u) ? (char)c : '.');
    }
    log_str(" clock="); log_dec(clock_now());
    log_str(" ms="); log_dec(start_ms);
    log_str(" battery="); log_dec(BATTERY);
    log_str(" free_kb="); log_dec(FREE_KB); log_nl();
    log_str("nand_blk_pages="); log_dec(MEM8(NAND_BLK_PG));
    log_str(" nand_total_sec=0x"); log_hex(MEM32(NAND_TOT_SEC), 8u); log_nl();

    log_str("[PTBL_RAW]"); log_nl();
    log_str("magic=");
    for (i = 0; i < 4u; i++) {
        u8 c = MEM8(PTBL_MEM + i);
        log_ch((c >= 32u && c < 127u) ? (char)c : '.');
    }
    log_str(" ver="); log_dec(pt[1]);
    count = pt[2];
    log_str(" count="); log_dec(count); log_nl();
    if (count > 20u)
        count = 20u;
    for (i = 0; i < count; i++) {
        const volatile u32 *e = pt + 3u + i * 6u;
        log_str("  pt["); log_dec(i); log_str("] type=0x"); log_hex(e[0], 8u);
        log_str(" attr="); log_dec(e[1]);
        log_str(" load="); log_dec(e[2]);
        log_str(" addr=0x"); log_hex(e[3], 8u);
        log_str(" start=0x"); log_hex(e[4], 6u);
        log_str(" len=0x"); log_hex(e[5], 6u); log_nl();
    }

    log_str("[DRIVER_SLOTS]"); log_nl();
    for (i = 0; i < 15u; i++) {
        log_str("  slot "); log_dec(i);
        log_str(": start=0x"); log_hex(sl[i * 2u], 6u);
        log_str(" len=0x"); log_hex(sl[i * 2u + 1u], 6u); log_nl();
    }

    log_str("[DRIVE_PROBE]"); log_nl();
    for (drv = 0x63u; drv <= 0x7Au; drv++) {
        s32 rs, rr;
        sec = 0;
        err[0] = err[1] = 0xDEADu;
        rs = blk_size(drv, &sec, err);
        log_str("  drv 0x"); log_hex(drv, 2u);
        log_str(" size_ret="); log_sdec(rs);
        log_str(" sec=0x"); log_hex(sec, 6u);
        log_str(" err=(0x"); log_hex(err[0], 8u);
        log_str(",0x"); log_hex(err[1], 8u); log_str(")");

        err[0] = err[1] = 0xDEADu;
        for (i = 0; i < 16u; i++)
            ((volatile u8 *)DUMP_BUF)[i] = 0;
        rr = blk_read(drv, 0u, (void *)DUMP_BUF, 1u, err);
        log_str(" rd_ret="); log_sdec(rr);
        log_str(" err=(0x"); log_hex(err[0], 8u);
        log_str(",0x"); log_hex(err[1], 8u); log_str(")");
        if (rr == 0) {
            u8 hd[16];
            for (i = 0; i < 16u; i++)
                hd[i] = buf[i];
            log_str(" head16=");
            log_head16(hd);
        }
        log_nl();
    }

    total_sec = 8u;                                      /* PTBL */
    for (i = 1u; i < 16u; i++) {
        sec = 0;
        err[0] = err[1] = 0;
        if (blk_size(parts[i].drv, &sec, err) == 0)
            total_sec += sec;
    }
    dump.sec_total = total_sec ? total_sec : 1u;

    if (log_flush() != 1) {
        dump.state = DUMP_FAIL;
        return;
    }

    log_str("[PARTITIONS]"); log_nl();
    p_idx = 0;
    phase = 1u;
    repost();
}

/* -------------------------------------------------------------------- dump phase */
static void finish_part_log(const char *status)
{
    u32 ms = now_ms() - p_t0;
    log_str("  "); log_str(parts[p_idx].name);
    log_str(" drv=0x"); log_hex(parts[p_idx].drv, 2u);
    log_str(" "); log_str(status);
    log_str(" secs="); log_dec(p_secs);
    log_str(" bytes="); log_dec(p_secs * 512u);
    log_str(" ok="); log_dec(p_ok);
    log_str(" bad="); log_dec(p_bad);
    log_str(" sum=0x"); log_hex(p_sum, 8u);
    log_str(" fnv=0x"); log_hex(p_fnv, 8u);
    log_str(" kind=");
    log_str(p_all_ff ? "ALL_FF" : p_all_00 ? "ALL_00" : "DATA");
    log_str(" ms="); log_dec(ms);
    log_str(" head16="); log_head16(p_head);
    log_nl();
}

static void finish_all(void)
{
    log_str("[SUMMARY] ok="); log_dec(dump.ok);
    log_str(" bad="); log_dec(dump.bad);
    log_str(" sec_done="); log_dec(dump.sec_done);
    log_str(" total_ms="); log_dec(now_ms() - start_ms); log_nl();
    log_flush();
    phase = 2u;
    dump.state = (dump.ok > 0 && dump.bad == 0) ? DUMP_DONE : DUMP_FAIL;
}

static void dump_abort(const char *why)
{
    close_part_file();
    log_str("[ABORT] reason="); log_str(why);
    if (p_idx < 16u) {
        log_str(" part="); log_str(parts[p_idx].name);
        log_str(" lba=0x"); log_hex(p_lba, 6u);
    }
    log_nl();
    log_str("[SUMMARY] ok="); log_dec(dump.ok);
    log_str(" bad="); log_dec(dump.bad);
    log_str(" sec_done="); log_dec(dump.sec_done);
    log_str(" total_ms="); log_dec(now_ms() - start_ms); log_nl();
    log_flush();
    phase = 2u;
    dump.state = dump.stop ? DUMP_STOPPED : DUMP_FAIL;
}

void dump_step(u32 *unused)
{
    u32 chunks = 0;
    (void)unused;

    if (dump.state != DUMP_BUSY)
        return;

    if (phase == 0) {
        probe_init();
        return;
    }

    if (phase != 1u)
        return;

    while (chunks < SLICE_CHUNKS) {
        char path[32];
        u32 i, n, err[2], res[2];

        if (dump.stop) {
            dump_abort("STOPPED");
            return;
        }
        if (MEM32(CARD_READY) != 1) {
            dump_abort("CARD_LOST");
            return;
        }
        if (p_idx >= 16u) {
            finish_all();
            return;
        }

        /* Special case: PTBL from already-loaded RAM mirror (0x41574840, 1024 B + 3072 B zero = 4096 B). */
        if (parts[p_idx].drv == 0) {
            volatile u8 *dst = (volatile u8 *)DUMP_BUF;
            const volatile u8 *src = (const volatile u8 *)PTBL_MEM;
            reset_part_stats();
            p_secs = 8u;
            for (i = 0; i < 1024u; i++)
                dst[i] = src[i];
            for (; i < 4096u; i++)
                dst[i] = 0;
            for (i = 0; i < 16u; i++)
                p_head[i] = dst[i];
            hash_buf((const u8 *)DUMP_BUF, 4096u);
            make_path(path, parts[p_idx].file);
            if (whole_file(path, (const void *)DUMP_BUF, 4096u) != 1) {
                log_str("  PTBL SD_WRITE_ERR"); log_nl();
                dump_abort("SD_WRITE_ERR");
                return;
            }
            p_ok = 8u;
            finish_part_log("OK");
            dump.ok++;
            dump.done++;
            dump.sec_done += 8u;
            p_idx++;
            log_flush();
            chunks++;
            continue;
        }

        /* Starting a new drive-backed partition. */
        if (p_lba == 0 && !fh_open) {
            s32 rs;
            reset_part_stats();
            err[0] = err[1] = 0;
            rs = blk_size(parts[p_idx].drv, &p_secs, err);
            if (rs != 0) {
                log_str("  "); log_str(parts[p_idx].name);
                log_str(" drv=0x"); log_hex(parts[p_idx].drv, 2u);
                log_str(" SIZE_ERR ret="); log_sdec(rs);
                log_str(" err=(0x"); log_hex(err[0], 8u);
                log_str(",0x"); log_hex(err[1], 8u); log_str(")"); log_nl();
                dump.bad++;
                dump.done++;
                p_idx++;
                chunks++;
                continue;
            }
            if (p_secs == 0) {
                log_str("  "); log_str(parts[p_idx].name);
                log_str(" drv=0x"); log_hex(parts[p_idx].drv, 2u);
                log_str(" SKIP sectors=0"); log_nl();
                dump.done++;
                p_idx++;
                chunks++;
                continue;
            }
        }

        /* Read one chunk (up to 64 sectors = 32 KiB). */
        n = p_secs - p_lba;
        if (n > DUMP_BUF_SECS)
            n = DUMP_BUF_SECS;

        err[0] = err[1] = 0;
        if (blk_read(parts[p_idx].drv, p_lba, (void *)DUMP_BUF, n, err) != 0) {
            u32 s, chunk_ok = 0, first_bad_lba = 0, first_e0 = 0, first_e1 = 0, err1[2];
            if (p_err_cnt < MAX_ERR_LOGS) {
                log_str("  [ERR drv=0x"); log_hex(parts[p_idx].drv, 2u);
                log_str(" lba=0x"); log_hex(p_lba, 6u);
                log_str(" n="); log_dec(n);
                log_str(" e0=0x"); log_hex(err[0], 8u);
                log_str(" e1=0x"); log_hex(err[1], 8u);
                log_str("]"); log_nl();
                p_err_cnt++;
            }
            /* Fallback: try sector by sector to isolate bad sectors or confirm READ_DENIED. */
            for (s = 0; s < n; s++) {
                err1[0] = err1[1] = 0;
                if (blk_read(parts[p_idx].drv, p_lba + s, (void *)(DUMP_BUF + s * 512u), 1u, err1) == 0) {
                    chunk_ok++;
                    p_ok++;
                } else {
                    volatile u8 *sec_ptr = (volatile u8 *)(DUMP_BUF + s * 512u);
                    if (p_bad == 0 || !first_e1) {
                        first_bad_lba = p_lba + s;
                        first_e0 = err1[0];
                        first_e1 = err1[1];
                    }
                    for (i = 0; i < 512u; i++)
                        sec_ptr[i] = 0xFFu;
                    p_bad++;
                }
            }
            if (p_lba == 0 && chunk_ok == 0) {
                log_str("  "); log_str(parts[p_idx].name);
                log_str(" drv=0x"); log_hex(parts[p_idx].drv, 2u);
                log_str(" READ_DENIED secs="); log_dec(p_secs);
                log_str(" err=(0x"); log_hex(first_e0, 8u);
                log_str(",0x"); log_hex(first_e1, 8u); log_str(")"); log_nl();
                dump.bad++;
                dump.done++;
                dump.sec_done += p_secs;
                p_lba = 0;
                p_idx++;
                log_flush();
                chunks++;
                continue;
            }
            if (first_e1 && p_err_cnt < MAX_ERR_LOGS) {
                log_str("  [SEC_BAD drv=0x"); log_hex(parts[p_idx].drv, 2u);
                log_str(" first_lba=0x"); log_hex(first_bad_lba, 6u);
                log_str(" e0=0x"); log_hex(first_e0, 8u);
                log_str(" e1=0x"); log_hex(first_e1, 8u);
                log_str("]"); log_nl();
                p_err_cnt++;
            }
        } else {
            p_ok += n;
        }

        if (p_lba == 0) {
            const volatile u8 *b = (const volatile u8 *)DUMP_BUF;
            for (i = 0; i < 16u; i++)
                p_head[i] = b[i];
        }
        hash_buf((const u8 *)DUMP_BUF, n * 512u);

        if (p_lba == 0) {
            make_path(path, parts[p_idx].file);
            if (whole_file(path, (const void *)DUMP_BUF, n * 512u) != 1) {
                log_str("  "); log_str(parts[p_idx].name); log_str(" SD_WRITE_ERR"); log_nl();
                dump_abort("SD_WRITE_ERR");
                return;
            }
            if (n < p_secs) {
                zero_fh();
                if (file_open(fh, path, 3u) != 0) {
                    log_str("  "); log_str(parts[p_idx].name); log_str(" SD_OPEN_ERR"); log_nl();
                    dump_abort("SD_OPEN_ERR");
                    return;
                }
                fh_open = 1u;
            }
        } else {
            res[0] = res[1] = 0;
            api_write(fh, (const void *)DUMP_BUF, n * 512u, res);
            if ((res[0] & 9u) || fh[3] != n * 512u) {
                log_str("  "); log_str(parts[p_idx].name); log_str(" SD_WRITE_ERR"); log_nl();
                dump_abort("SD_WRITE_ERR");
                return;
            }
        }

        p_lba += n;
        dump.sec_done += n;
        chunks++;

        if (p_lba >= p_secs) {
            close_part_file();
            finish_part_log(p_bad == 0 ? "OK" : "PARTIAL");
            if (p_bad == 0)
                dump.ok++;
            else
                dump.bad++;
            dump.done++;
            p_lba = 0;
            p_idx++;
            if (p_idx <= 5u)
                log_flush();
        }
    }

    repost();
}
