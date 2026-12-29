/* Dedicated Yi M1 Mutual Transfer Alliance (互传联盟) engine.
 * Non-blocking state machine:
 *   - Worker task ONLY runs short slices (BLE+DCIM scan, GATT handshake, log flush, 100ms select() slice).
 *   - SoftAP startup (0x163858) and Wi-Fi state polling run in mta_tick() on the GUI/main task.
 *   - Detailed diagnostic log flushed incrementally to SD card root: \MTA.LOG. */
#include "mta_ui.h"
#include "mta_dev.h"
#include "mta_crypto.h"
#include "mta_tls.h"
#include "mta_proto.h"
#include "mta_sock.h"
#include "mta_wifi.h"
#include "mta_ble.h"
#include "../module/xh.h"

#ifndef MTA_RAM
#define MTA_RAM       0x41650000u
#endif
#ifdef EXT32PLUS
#define MTA_LOG_BUF   (MTA_RAM + 0x0000u)
#define MTA_LOG_MAX   0x1000u
#define MTA_ZIP_BUF   (MTA_RAM + 0x1000u)
#define MTA_ZIP_SIZE  0x2000u
#define MTA_TLS_WS    ((mta_tls_conn *)(MTA_RAM + 0x3000u))
#define MTA_TLS_DL    ((mta_tls_conn *)(MTA_RAM + 0x4C00u))
_Static_assert(sizeof(mta_tls_conn) <= 0x1C00u, "mta_tls_conn exceeds 7KB slot");
#else
#define MTA_LOG_BUF   (MTA_RAM + 0x0000u)
#define MTA_LOG_MAX   0x4000u
#define MTA_ZIP_BUF   (MTA_RAM + 0x4000u)
#define MTA_ZIP_SIZE  0x4000u
#define MTA_TLS_WS    ((mta_tls_conn *)(MTA_RAM + 0x8000u))
#define MTA_TLS_DL    ((mta_tls_conn *)(MTA_RAM + 0xA000u))
#endif

#define FW_VER_MEM    0x00834674u
#define BATTERY_MEM   MEM32(0xC14010C4)
#define DCIM_FOLDER   ((volatile const char *)0xC14038D4u)

typedef void (*fn_dcf_scan_t)(u32);
typedef int  (*fn_dcf_count_t)(void);
typedef void (*fn_dcf_sel_t)(int);
typedef void (*fn_dcf_load_t)(void);
typedef void (*fn_dcf_entry_t)(char *out20, int idx);

#define FW_DCF_SCAN   ((fn_dcf_scan_t)0x000F36A8u)
#define FW_DCF_COUNT  ((fn_dcf_count_t)0x00032A98u)
#define FW_DCF_SEL    ((fn_dcf_sel_t)0x000F6D2Cu)
#define FW_DCF_LOAD   ((fn_dcf_load_t)0x000F6DF0u)
#define FW_DCF_ENTRY  ((fn_dcf_entry_t)0x0002BFF0u)

extern s32 whole_file(char *path, const void *data, u32 n);

struct mta_status mta_st;

static mta_ble_dev g_devs[MTA_BLE_MAX_DEVS];
static mta_raw_ev g_raw_evs[MTA_RAW_EV_MAX];
static mta_file_item g_files[10];
static mta_device_info g_peer_info;
static mta_rng_ctx g_rng;
static uint32_t g_log_len;
static uint32_t g_mta_flushed;
static char g_target_path[64];

void mta_set_target_file(const char *path) {
    if (!path || !path[0]) {
        g_target_path[0] = 0;
        return;
    }
    int i = 0;
    while (path[i] && i + 1 < (int)sizeof(g_target_path)) {
        g_target_path[i] = path[i];
        i++;
    }
    g_target_path[i] = 0;
}

static volatile uint32_t g_job_kind; /* 0 none, 1 ble+dcim scan, 2 flush_log, 3 ble_handshake, 4 tcp_slice */
static volatile uint32_t g_stop;
static volatile uint32_t g_scan_only;
static volatile uint32_t g_skip_ble_scan;
static volatile uint32_t g_mode;
static volatile uint32_t g_dev_idx;
static volatile uint32_t g_ap_wait_t0;
static volatile uint32_t g_last_wst;  /* 0 unset, else wst + 1 */
static volatile uint32_t g_saw_ap_up;
static volatile uint32_t g_mta_owns_ap;
static volatile uint32_t g_stop_wait_t0;
static volatile uint32_t g_handshake_done;
static volatile int32_t  g_srv_fd;    /* 0 closed, else fd + 1 */
static volatile int32_t  g_ws_fd;     /* 0 closed, else fd + 1 */
static volatile uint32_t g_ws_stage;  /* 0 wait ws, 1 wait vn ack, 2 wait status, 3 dl done */
static volatile uint32_t g_dl_done_t0;
static volatile uint32_t g_srv_t0;
static volatile uint32_t g_last_offer_t0;
static volatile uint32_t g_reoffer_cnt;
static volatile uint32_t g_worker_busy;
static int32_t g_cpu2_patch_rc;

/* Build deterministic 16-char lowercase hex sender ID from camera Wi-Fi MAC
 * (matches modern OEM MTA v1 16-char device ID used in both P2pInfo.id and sendRequest.senderId). */
static void mta_get_sender_id16(char out[20]) {
    char mac[18];
    m1_wifi_get_mac_str(mac);
    int p = 0;
    for (int i = 0; mac[i] && p < 12; i++) {
        if (mac[i] != ':') out[p++] = mac[i];
    }
    while (p < 12) out[p++] = '0';
    out[p++] = 'a'; out[p++] = '1'; out[p++] = 'b'; out[p++] = '2';
    out[p] = 0;
}

/* ----------------------------------------------------------- \MTA.LOG (SD root) */
static void log_ch(char c) {
    if (g_log_len + 1 < MTA_LOG_MAX) {
        ((volatile char *)MTA_LOG_BUF)[g_log_len++] = c;
        ((volatile char *)MTA_LOG_BUF)[g_log_len] = 0;
    }
}

static void mta_log_wrap_if_needed(void) {
    if (g_log_len < MTA_LOG_MAX - 512u) return;
    volatile char *buf = (volatile char *)MTA_LOG_BUF;
    uint32_t total = g_log_len;
    uint32_t cut = total >> 1;
    while (cut < total && buf[cut] != '\n') cut++;
    if (cut < total) cut++;
    else cut = total >> 1;
    static const char WRAP_HDR[] = "--- WRAP ---\r\n";
    uint32_t hlen = sizeof(WRAP_HDR) - 1u;
    uint32_t keep = total - cut;
    for (uint32_t i = 0u; i < keep; i++) buf[hlen + i] = buf[cut + i];
    for (uint32_t i = 0u; i < hlen; i++) buf[i] = WRAP_HDR[i];
    g_log_len = hlen + keep;
    buf[g_log_len] = 0;
    if (g_mta_flushed >= cut) g_mta_flushed = hlen + (g_mta_flushed - cut);
    else g_mta_flushed = hlen;
}
static void log_raw(const char *s) { while (*s) log_ch(*s++); }
static void log_nl(void) { log_ch('\r'); log_ch('\n'); }
static void log_hex(uint32_t v, int digits) {
    static const char HX[] = "0123456789ABCDEF";
    for (int i = digits - 1; i >= 0; i--)
        log_ch(HX[(v >> (i * 4)) & 0xFu]);
}
static void log_dec(uint32_t v) {
    char tmp[12]; int n = 0;
    if (!v) { log_ch('0'); return; }
    while (v) { tmp[n++] = (char)('0' + (v % 10u)); v /= 10u; }
    while (n > 0) log_ch(tmp[--n]);
}
static void log_sdec(int32_t v) {
    if (v < 0) { log_ch('-'); log_dec((uint32_t)(-v)); }
    else log_dec((uint32_t)v);
}
static void mta_log(const char *s) {
    log_raw("["); log_dec(now_ms()); log_raw("] ");
    log_raw(s); log_nl();
}
const void *mta_log_ptr(void) { return (const void *)MTA_LOG_BUF; }
uint32_t    mta_log_size(void) { return g_log_len; }

static void mta_log_flush_sync(void) {
    if (g_log_len > g_mta_flushed) {
        if (dev_sd_append_log("\\MTA.LOG", (const char *)MTA_LOG_BUF + g_mta_flushed, g_log_len - g_mta_flushed) > 0)
            g_mta_flushed = g_log_len;
    }
}
static void log_env_header(const char *title) {
    mta_log_wrap_if_needed();
    char mac[18];
    m1_wifi_get_mac_str(mac);
    log_raw("=== "); log_raw(title); log_raw(" ==="); log_nl();
    log_raw("FW="); log_raw((const char *)FW_VER_MEM);
    log_raw(" BAT="); log_dec(BATTERY_MEM);
    log_raw(" MAC="); log_raw(mac);
    log_raw(" WIFI_ST="); log_dec((uint32_t)m1_wifi_state());
    log_raw(" T="); log_dec(now_ms());
    log_nl();
}
static void log_mac6(const uint8_t m[6]) {
    for (int i = 0; i < 6; i++) {
        log_hex(m[i], 2);
        if (i < 5) log_ch(':');
    }
}
static void log_scan_report(int n, const mta_scan_diag *d) {
    log_raw("BLE DIAG: bt_inited="); log_dec(d->bt_inited);
    log_raw(" cmd_pend="); log_dec(d->cmd_pend_pre);
    log_raw(" r0(dis)="); log_sdec(d->r0_dis);
    log_raw(" r1(0x200B)="); log_sdec(d->r1_param);
    log_raw(" st1=0x"); log_hex(d->st1_param, 2);
    log_raw(" r2(0x200C)="); log_sdec(d->r2_en);
    log_raw(" st2=0x"); log_hex(d->st2_en, 2);
    log_raw(" cb_total="); log_dec(d->cb_total);
    log_raw(" raw_saved="); log_sdec(d->raw_saved);
    log_raw(" devs="); log_sdec(n);
    log_nl();

    for (int i = 0; i < d->raw_saved; i++) {
        log_raw("  EV#"); log_dec(g_raw_evs[i].seq);
        log_raw(" type=0x"); log_hex(g_raw_evs[i].etype, 8);
        log_raw(" hex=");
        for (int b = 0; b < 76; b++) log_hex(g_raw_evs[i].bytes[b], 2);
        log_nl();
    }
    for (int i = 0; i < n; i++) {
        log_raw("  DEV#"); log_dec((uint32_t)i);
        log_raw(" "); log_mac6(g_devs[i].addr);
        log_raw(" t="); log_dec(g_devs[i].addr_type);
        log_raw(" adv="); log_dec(g_devs[i].adv_type);
        log_raw(" rssi="); log_sdec(g_devs[i].rssi);
        log_raw(" mta=v"); log_dec(g_devs[i].mta_ver);
        if (g_devs[i].sender_id[0]) {
            log_raw(" id="); log_raw(g_devs[i].sender_id);
        }
        log_raw(" name=\""); log_raw(g_devs[i].name); log_raw("\"");
        log_nl();
    }
}

/* ----------------------------------------------------------- Real /DCIM/ scanner */
static int trim_copy(char *dst, int cap, const char *src, int max_in) {
    int n = 0;
    for (int i = 0; i < max_in && n + 1 < cap; i++) {
        char c = src[i];
        if (!c || c == ' ') break;
        dst[n++] = c;
    }
    dst[n] = 0;
    return n;
}

static int scan_latest_dcim_files(int max_files) {
    if (max_files > 10) max_files = 10;
    mta_memset(g_files, 0, sizeof(g_files));
    mta_st.file_count = 0;
    mta_st.total_bytes = 0;

    if (g_target_path[0] != 0) {
        u32 fh[4] = {0, 0, 0, 0};
        if (file_open(fh, g_target_path, 0u) == 0) {
            u32 sz = file_size(fh);
            file_close(fh);
            if (sz > 0) {
                mta_file_item *fi = &g_files[0];
                mta_strcopy(fi->path, g_target_path, sizeof(fi->path));
                const char *bn = g_target_path;
                for (const char *p = g_target_path; *p; p++) {
                    if (*p == '\\' || *p == '/') bn = p + 1;
                }
                int zn = 0;
                fi->name[zn++] = '0';
                fi->name[zn++] = '/';
                for (int k = 0; bn[k] && zn + 1 < (int)sizeof(fi->name); k++)
                    fi->name[zn++] = bn[k];
                fi->name[zn] = 0;
                int bl = (int)mta_strlen(bn);
                if (bl >= 4 && (bn[bl - 3] == 'M' || bn[bl - 3] == 'm') &&
                    (bn[bl - 2] == 'P' || bn[bl - 2] == 'p') && bn[bl - 1] == '4')
                    mta_strcopy(fi->mime, "video/mp4", sizeof(fi->mime));
                else
                    mta_strcopy(fi->mime, "image/jpeg", sizeof(fi->mime));
                fi->size = sz;
                mta_st.file_count = 1;
                mta_st.total_bytes = sz;
                log_raw("TARGET FILE#0 path="); log_raw(fi->path);
                log_raw(" size="); log_dec(sz); log_nl();
                g_target_path[0] = 0;
                return 1;
            }
        }
        g_target_path[0] = 0;
    }

    FW_DCF_SCAN(0);
    int total = FW_DCF_COUNT();
    log_raw("DCIM scan: total="); log_sdec(total); log_nl();
    if (total <= 0) return 0;

    int count = 0;
    uint32_t total_bytes = 0;
    for (int idx = total - 1; idx >= 0 && count < max_files; idx--) {
        char entry[20];
        mta_memset(entry, 0, sizeof(entry));
        FW_DCF_SEL(idx);
        FW_DCF_LOAD();
        FW_DCF_ENTRY(entry, idx);

        char folder[12], name[12], ext[8];
        char fraw[8];
        for (int k = 0; k < 8; k++) fraw[k] = DCIM_FOLDER[k];
        if (trim_copy(folder, sizeof(folder), fraw, 8) == 0) continue;
        if (trim_copy(name, sizeof(name), entry, 8) == 0) continue;
        if (trim_copy(ext, sizeof(ext), entry + 8, 3) == 0) continue;

        /* Build SD path: \DCIM\<folder>\<name>.<ext> */
        mta_file_item *fi = &g_files[count];
        int p = 0;
        const char *pfx = "\\DCIM\\";
        while (*pfx) fi->path[p++] = *pfx++;
        for (int k = 0; folder[k]; k++) fi->path[p++] = folder[k];
        fi->path[p++] = '\\';
        for (int k = 0; name[k]; k++) fi->path[p++] = name[k];
        fi->path[p++] = '.';
        for (int k = 0; ext[k]; k++) fi->path[p++] = ext[k];
        fi->path[p] = 0;

        /* Verify on SD card and read exact file size */
        u32 fh[4] = {0, 0, 0, 0};
        if (file_open(fh, fi->path, 0u) != 0) continue;
        u32 sz = file_size(fh);
        file_close(fh);
        if (sz == 0) continue;

        /* Build ZIP entry name: "<idx>/<name>.<ext>" */
        int zn = 0;
        fi->name[zn++] = (char)('0' + count);
        fi->name[zn++] = '/';
        for (int k = 0; name[k] && zn + 1 < (int)sizeof(fi->name); k++) fi->name[zn++] = name[k];
        if (zn + 1 < (int)sizeof(fi->name)) fi->name[zn++] = '.';
        for (int k = 0; ext[k] && zn + 1 < (int)sizeof(fi->name); k++) fi->name[zn++] = ext[k];
        fi->name[zn] = 0;

        if ((ext[0] == 'M' || ext[0] == 'm') && (ext[1] == 'P' || ext[1] == 'p') && ext[2] == '4')
            mta_strcopy(fi->mime, "video/mp4", sizeof(fi->mime));
        else
            mta_strcopy(fi->mime, "image/jpeg", sizeof(fi->mime));

        fi->size = sz;
        total_bytes += sz;
        log_raw("  FILE#"); log_dec((uint32_t)count);
        log_raw(" path="); log_raw(fi->path);
        log_raw(" size="); log_dec(sz);
        log_nl();
        count++;
    }

    mta_st.file_count = (uint32_t)count;
    mta_st.total_bytes = total_bytes;
    return count;
}

/* ----------------------------------------------------------- Worker posting */
static void mta_worker_entry(u32 *arg) {
    (void)arg;
    mta_step();
}

static void post_job(uint32_t kind) {
    if (g_worker_busy) return;
    g_job_kind = kind;
    g_worker_busy = 1;
    u32 a = kind;
    file_job(mta_worker_entry, &a, 4);
}

static void close_ws_socket(void) {
    int err = 0;
    if (g_ws_fd > 0) {
        mta_tls_close(MTA_TLS_WS);
        m1_closesocket((int)(g_ws_fd - 1), &err);
        g_ws_fd = 0;
    }
}

static void close_sockets(void) {
    int err = 0;
    close_ws_socket();
    if (g_srv_fd > 0) {
        m1_closesocket((int)(g_srv_fd - 1), &err);
        g_srv_fd = 0;
    }
}

/* ----------------------------------------------------------- TLS / File I/O */
static int m1_tls_rd(void *ctx, uint8_t *buf, int len) {
    int fd = (int)(uintptr_t)ctx, err = 0;
    return m1_recv(fd, buf, len, 0, &err);
}
static int m1_tls_wr(void *ctx, const uint8_t *buf, int len) {
    int fd = (int)(uintptr_t)ctx, err = 0;
    return m1_send(fd, buf, len, 0, &err);
}
static u32 g_rd_fh[4];
static uint32_t g_rd_open;
static int g_rd_idx;
static uint32_t g_rd_pos;

static void m1_file_rd_close(void) {
    if (g_rd_open) {
        file_close(g_rd_fh);
        g_rd_open = 0u;
    }
}

static int m1_file_rd(void *ctx, int idx, uint32_t off, uint8_t *buf, int len) {
    (void)ctx;
    if (idx < 0 || idx >= (int)mta_st.file_count) return -1;
    if (g_rd_open && (g_rd_idx != idx || g_rd_pos != off))
        m1_file_rd_close();
    if (!g_rd_open) {
        mta_memset(g_rd_fh, 0, sizeof(g_rd_fh));
        if (file_open(g_rd_fh, g_files[idx].path, 0u) != 0) return -2;
        if (off > 0u) {
            u32 res = 0u;
            g_rd_fh[1] = off;
            g_rd_fh[2] = 0u;
            file_seek(g_rd_fh, 0u, &res);
        }
        g_rd_open = 1u;
        g_rd_idx = idx;
        g_rd_pos = off;
    }
    file_read(g_rd_fh, buf, (u32)len);
    int got = (int)g_rd_fh[3];
    if (got > 0) g_rd_pos += (uint32_t)got;
    if (got <= 0 || g_rd_pos >= g_files[idx].size)
        m1_file_rd_close();
    return got;
}
static void on_progress(void *ctx, uint32_t sent, uint32_t total) {
    (void)ctx;
    mta_st.sent_bytes = sent;
    mta_st.total_bytes = total;
}

static void seed_rng(void) {
    uint32_t t = now_ms();
    uint8_t s[16];
    for (int i = 0; i < 4; i++) {
        s[i] = (uint8_t)(t >> (i * 8));
        s[4 + i] = (uint8_t)(t ^ (0xA55A0000u + (uint32_t)i * 31u));
        s[8 + i] = (uint8_t)(mta_st.dev_count + (uint32_t)i);
        s[12 + i] = (uint8_t)(0x4D + i);
    }
    mta_rng_seed(&g_rng, s, sizeof(s));
}

int mta_get_dev_label(uint32_t idx, char *out, int cap) {
    if (!out || cap < 8 || idx >= mta_st.dev_count || !g_devs[idx].is_mta)
        return 0;
    const mta_ble_dev *d = &g_devs[idx];
    const char *pfx = "MTA ";
    if (d->brand_id == 30 || d->mta_ver == 3) pfx = "MI ";
    else if (d->brand_id >= 41 && d->brand_id <= 45) pfx = "1+ ";
    else if (d->brand_id >= 10 && d->brand_id <= 19) pfx = "OP ";
    else if (d->brand_id >= 20 && d->brand_id <= 29) pfx = "VV ";
    else if ((d->brand_id >= 140 && d->brand_id <= 149) || (d->brand_id >= 80 && d->brand_id <= 89)) pfx = "HR ";
    else if (d->brand_id >= 50 && d->brand_id <= 59) pfx = "MZ ";

    int p = 0;
    while (*pfx && p + 1 < cap) out[p++] = *pfx++;

    int an = 0;
    for (int i = 0; d->name[i] && an < 16 && p + 1 < cap; i++) {
        uint8_t c = (uint8_t)d->name[i];
        if (c >= 0x20 && c <= 0x7E) {
            out[p++] = (char)c;
            an++;
        }
    }
    if (an == 0 && p + 5 < cap) {
        static const char HX[] = "0123456789ABCDEF";
        out[p++] = HX[d->addr[4] >> 4];
        out[p++] = HX[d->addr[4] & 15];
        out[p++] = ':';
        out[p++] = HX[d->addr[5] >> 4];
        out[p++] = HX[d->addr[5] & 15];
    }

    int r = (int)d->rssi;
    if (r < 0) r = -r;
    if (p + 2 < cap) {
        out[p++] = ' ';
        out[p++] = '-';
        char tmp[6]; int tn = 0;
        if (r == 0) tmp[tn++] = '0';
        while (r > 0 && tn < 5) { tmp[tn++] = (char)('0' + (r % 10)); r /= 10; }
        while (tn > 0 && p + 1 < cap) out[p++] = tmp[--tn];
    }
    out[p] = 0;
    return 1;
}

/* ----------------------------------------------------------- Public triggers */
void mta_start_scan(void) {
    if (mta_st.state >= 1 && mta_st.state <= 4) return;
    if (g_mta_owns_ap) {
        m1_wifi_stop_ap();
        g_mta_owns_ap = 0;
    }
    g_stop = 0;
    g_scan_only = 1;
    g_skip_ble_scan = 0;
    mta_st.err = 0;
    mta_st.state = 1;
    log_env_header("YI M1 MTA SCAN START");
    post_job(1);
}

void mta_start_send(uint32_t mode, uint32_t dev_idx) {
    if (mta_st.state >= 1 && mta_st.state <= 4) return;
    g_stop = 0;
    g_scan_only = 0;
    g_skip_ble_scan = 0;
    g_mode = mode;
    g_dev_idx = dev_idx;
    g_saw_ap_up = 0;
    g_last_wst = 0;
    g_handshake_done = 0;
    g_reoffer_cnt = 0;
    g_last_offer_t0 = 0;
    g_ws_stage = 0;
    g_dl_done_t0 = 0;
    mta_st.err = 0;
    mta_st.sent_bytes = 0;
    mta_st.state = 1;
    log_env_header("YI M1 MTA SESSION START");
    seed_rng();
    post_job(1);
}

void mta_start_send_dev(uint32_t mode, uint32_t dev_idx) {
    if (mta_st.state >= 1 && mta_st.state <= 4) return;
    if (dev_idx >= mta_st.dev_count || !g_devs[dev_idx].is_mta) {
        mta_start_send(mode, 0);
        return;
    }
    g_stop = 0;
    g_scan_only = 0;
    g_skip_ble_scan = 1;
    g_mode = mode;
    g_dev_idx = dev_idx;
    g_saw_ap_up = 0;
    g_last_wst = 0;
    g_handshake_done = 0;
    g_reoffer_cnt = 0;
    g_last_offer_t0 = 0;
    g_ws_stage = 0;
    g_dl_done_t0 = 0;
    mta_st.err = 0;
    mta_st.sent_bytes = 0;
    mta_st.state = 1;
    log_env_header("YI M1 MTA DIRECT SEND");
    seed_rng();
    post_job(1);
}

void mta_stop(void) {
    g_stop = 1;
    if (!g_worker_busy) close_sockets();
    if (g_mta_owns_ap) {
        m1_wifi_stop_ap();
        g_mta_owns_ap = 0;
    }
    if (mta_st.state >= 1 && mta_st.state <= 4) {
        mta_log("USER STOP");
        mta_st.state = 6;
        if (!g_worker_busy) post_job(2);
    }
}

void mta_close_session(void) {
    g_stop = 1;
    if (!g_worker_busy) close_sockets();
    if (g_mta_owns_ap) {
        m1_wifi_stop_ap();
        g_mta_owns_ap = 0;
    }
    if (mta_st.state >= 1 && mta_st.state <= 4) {
        mta_st.state = 6;
    }
}

/* Called from pages_tick() on GUI/main task (~100 ms) — NEVER blocks! */
void mta_tick(uint32_t restarted) {
    if (restarted) {
        g_worker_busy = 0;
        g_job_kind = 0;
        g_srv_fd = 0;
        g_ws_fd = 0;
        g_handshake_done = 0;
        g_ws_stage = 0;
        if (mta_st.state >= 1 && mta_st.state <= 4)
            mta_st.state = 0;
        return;
    }

    dev_diag_tick();

    uint32_t st = mta_st.state;
    if (st == 2 && !g_worker_busy) {
        /* Start SoftAP on the GUI task so the worker task is 100% free! */
        if (g_stop) {
            mta_log("Stopped before SoftAP");
            mta_st.state = 6;
            post_job(2);
            return;
        }
        if (m1_wifi_is_stopping()) {
            if (g_stop_wait_t0 == 0) g_stop_wait_t0 = now_ms();
            if (now_ms() - g_stop_wait_t0 < 3000u) return;
        }
        g_stop_wait_t0 = 0;
        mta_log("Starting SoftAP SSID=" MTA_AP_SSID " PSK=" MTA_AP_PSK " IP=" MTA_AP_IP);
        int ap_ok = m1_wifi_start_ap(MTA_AP_SSID, MTA_AP_PSK);
        if (ap_ok == 1) g_mta_owns_ap = 1;
        log_raw("SoftAP start ret="); log_sdec(ap_ok);
        log_raw(" wifi_st="); log_sdec(m1_wifi_state()); log_nl();
        g_ap_wait_t0 = now_ms();
        g_last_wst = (uint32_t)(m1_wifi_state() + 1);
        g_saw_ap_up = (m1_wifi_state() >= 1);
        g_handshake_done = 0;
        mta_st.state = 3;
        post_job(2);
        return;
    }

    if (st == 3) {
        int wst = m1_wifi_state();
        if ((uint32_t)(wst + 1) != g_last_wst) {
            g_last_wst = (uint32_t)(wst + 1);
            log_raw("["); log_dec(now_ms()); log_raw("] WIFI_ST -> "); log_sdec(wst); log_nl();
            if (wst >= 1) g_saw_ap_up = 1;
            if (!g_worker_busy) post_job(2);
        }
        if (g_stop || (g_saw_ap_up && wst == 0)) {
            m1_wifi_uninstall_cpu2_p2p_hook();
            mta_log("SoftAP closed");
            mta_st.state = 6;
            if (!g_worker_busy) post_job(2);
            return;
        }
        /* Trigger BLE GATT handshake once SoftAP is up and an MTA device was discovered */
        if (wst >= 1 && !g_handshake_done && !g_worker_busy && mta_st.mta_count > 0) {
            g_handshake_done = 1;
            post_job(3);
            return;
        }
        /* Open TCP/TLS 8443 early once SoftAP is up (do not wait for WIFI_ST=2) */
        if (wst >= 1 && !g_worker_busy && (g_handshake_done || mta_st.mta_count == 0)) {
            mta_log("Opening TCP/TLS 8443 early (SoftAP up)");
            dev_log_line("MTA", "listen 8443 early", 1);
            g_ws_stage = 0;
            g_dl_done_t0 = 0;
            g_srv_t0 = now_ms();
            mta_st.state = 4;
            post_job(4);
            return;
        }
        if (now_ms() - g_ap_wait_t0 > 60000u) {
            m1_wifi_uninstall_cpu2_p2p_hook();
            mta_log("Timeout (60s) waiting for phone to join SoftAP");
            mta_st.err = -1;
            mta_st.state = 6;
            if (!g_worker_busy) post_job(2);
        }
        return;
    }

    if (st == 4) {
        int wst = m1_wifi_state();
        if ((uint32_t)(wst + 1) != g_last_wst) {
            g_last_wst = (uint32_t)(wst + 1);
            log_raw("["); log_dec(now_ms()); log_raw("] WIFI_ST -> "); log_sdec(wst); log_nl();
            if (wst >= 1) g_saw_ap_up = 1;
            if (wst == 2) {
                mta_log("Phone joined SoftAP (WIFI_ST=2)!");
                dev_log_line("MTA", "phone joined WIFI_ST=2", 1);
                g_srv_t0 = now_ms();
            }
            if (!g_worker_busy) post_job(2);
        }
        if (!g_worker_busy) {
            if (g_stop || wst == 0 || (now_ms() - g_srv_t0 > 60000u)) {
                close_sockets();
                m1_wifi_uninstall_cpu2_p2p_hook();
                mta_log("Server stopped/timeout");
                mta_st.state = (mta_st.sent_bytes > 0) ? 5 : 6;
                post_job(2);
                return;
            }
            if (g_ws_stage == 3 && g_dl_done_t0 > 0 && (now_ms() - g_dl_done_t0 > 5000u)) {
                close_sockets();
                mta_log("Transfer finished (post-download wait done)");
                mta_st.state = 5;
                post_job(2);
                return;
            }
            /* Periodic P2pInfo re-offer (MTA-rs 4.3 / nekodrop#750): if phone has not yet joined SoftAP,
             * re-write credentials every 8s (up to 3 times) in case first contact only registered our ID. */
            if (wst == 1 && g_ws_fd <= 0 && mta_st.mta_count > 0 && g_reoffer_cnt < 3u &&
                g_last_offer_t0 > 0u && (now_ms() - g_last_offer_t0 >= 8000u)) {
                g_reoffer_cnt++;
                g_last_offer_t0 = now_ms();
                post_job(5);
                return;
            }
            post_job(4);
        }
    }
}

/* Short non-blocking slice executed inside the worker task */
void mta_step(void) {
    uint32_t kind = g_job_kind;
    g_job_kind = 0;

    if (kind == 1) {
        if (!g_skip_ble_scan) {
            for (int w = 0; w < 20 && !g_stop && m1_wifi_is_stopping(); w++)
                dly_tsk(50);
            mta_scan_diag diag;
            int n = m1_ble_scan(g_devs, MTA_BLE_MAX_DEVS, 4000, &g_stop,
                                g_raw_evs, &diag, mta_log);
            if (n < 0) {
                mta_st.err = n;
                mta_st.dev_count = 0;
                mta_st.mta_count = 0;
                mta_log("BLE scan aborted/not ready");
                mta_log_flush_sync();
                if (g_scan_only || g_stop) {
                    mta_st.state = 6;
                    g_worker_busy = 0;
                    return;
                }
            } else {
                mta_st.dev_count = (uint32_t)n;
                uint32_t mc = 0;
                for (int i = 0; i < n; i++) if (g_devs[i].is_mta) mc++;
                mta_st.mta_count = mc;
                log_scan_report(n, &diag);
            }
        } else {
            log_raw("Skipping BLE rescan; selected DEV#");
            log_dec(g_dev_idx);
            log_raw(" "); log_mac6(g_devs[g_dev_idx].addr);
            log_nl();
        }

        if (g_scan_only || g_stop) {
            mta_log(g_stop ? "SCAN STOPPED" : "SCAN DONE");
            mta_log_flush_sync();
            mta_st.state = g_stop ? 6 : 5;
        } else {
            int max_f = (g_mode == 0) ? 1 : (g_mode == 1 ? 5 : 10);
            int fn = scan_latest_dcim_files(max_f);
            mta_log_flush_sync();
            if (fn <= 0) {
                mta_log("NO DCIM FILES FOUND");
                mta_log_flush_sync();
                mta_st.err = -2;
                mta_st.state = 6;
            } else {
                mta_st.state = 2; /* hand off to mta_tick() on GUI task to start SoftAP */
            }
        }
    } else if (kind == 2) {
        mta_log_flush_sync();
    } else if (kind == 3 || kind == 5) {
        char mac[18], sid16[20];
        m1_wifi_get_mac_str(mac);
        mta_get_sender_id16(sid16);
        uint32_t freq_mhz = m1_wifi_get_freq_mhz();
        if (kind == 3) {
            /* Let shared 2.4 GHz Wi-Fi/BT radio finish starting SoftAP before BLE connect */
            for (int s = 0; s < 10 && !g_stop; s++) dly_tsk(100);
            freq_mhz = m1_wifi_get_freq_mhz();
            {
                uint32_t st2[7];
                m1_wifi_get_cpu2_p2p_status(st2);
                log_raw("CPU2 patch_rc="); log_sdec(g_cpu2_patch_rc);
                log_raw(" cpu2_booted="); log_dec(*(volatile uint32_t *)0xC0A02100u);
                log_nl();
                log_raw("CPU2 P2P_IE magic="); log_hex(st2[0], 8);
                log_raw(" calls="); log_dec(st2[1]);
                log_raw(" rc_bss="); log_sdec((int32_t)st2[2]);
                log_raw(" chspec=0x"); log_hex(st2[3], 4);
                log_raw(" freq="); log_dec(freq_mhz);
                log_raw(" rc_mac="); log_sdec((int32_t)st2[4]);
                log_nl();
                mta_log_flush_sync();
            }
        } else {
            log_raw("GATT re-offer #"); log_dec(g_reoffer_cnt);
            log_raw(" freq="); log_dec(freq_mhz); log_nl();
        }
        if (g_skip_ble_scan && g_dev_idx < mta_st.dev_count && g_devs[g_dev_idx].is_mta) {
            uint32_t i = g_dev_idx;
            log_raw("GATT handshake (selected) DEV#"); log_dec(i);
            log_raw(" "); log_mac6(g_devs[i].addr);
            log_raw(" bid="); log_dec(g_devs[i].brand_id);
            log_raw(" name=\""); log_raw(g_devs[i].name); log_raw("\""); log_nl();
            int hrc = m1_ble_handshake(&g_devs[i], &g_rng, sid16,
                                       MTA_AP_SSID, MTA_AP_PSK, mac,
                                       MTA_PORT_DEFAULT, freq_mhz, "YI M1", mta_st.file_count,
                                       &g_peer_info, &g_stop, mta_log);
            log_raw("GATT handshake rc="); log_sdec(hrc); log_nl();
            if (kind == 3 && (hrc == -12 || hrc == -16) && !g_stop) {
                mta_log("GATT retry #1 after 500ms");
                dly_tsk(500);
                hrc = m1_ble_handshake(&g_devs[i], &g_rng, sid16,
                                       MTA_AP_SSID, MTA_AP_PSK, mac,
                                       MTA_PORT_DEFAULT, freq_mhz, "YI M1", mta_st.file_count,
                                       &g_peer_info, &g_stop, mta_log);
                log_raw("GATT retry #1 rc="); log_sdec(hrc); log_nl();
            }
            if (kind == 3 && (hrc == -12 || hrc == -16) && !g_stop) {
                mta_log("GATT RPA refresh rescan (2.5s)");
                dly_tsk(500);
                mta_scan_diag diag;
                int rn = m1_ble_scan(g_devs, MTA_BLE_MAX_DEVS, 2500, &g_stop,
                                     g_raw_evs, &diag, mta_log);
                mta_st.dev_count = (rn > 0) ? (uint32_t)rn : 0;
                uint32_t mc = 0;
                for (int k = 0; k < rn; k++) if (g_devs[k].is_mta) mc++;
                mta_st.mta_count = mc;
                for (int k = 0; k < rn && !g_stop; k++) {
                    if (!g_devs[k].is_mta) continue;
                    log_raw("GATT retry #2 DEV#"); log_dec((uint32_t)k);
                    log_raw(" "); log_mac6(g_devs[k].addr);
                    log_raw(" name=\""); log_raw(g_devs[k].name); log_raw("\""); log_nl();
                    hrc = m1_ble_handshake(&g_devs[k], &g_rng, sid16,
                                           MTA_AP_SSID, MTA_AP_PSK, mac,
                                           MTA_PORT_DEFAULT, freq_mhz, "YI M1", mta_st.file_count,
                                           &g_peer_info, &g_stop, mta_log);
                    log_raw("GATT retry #2 rc="); log_sdec(hrc); log_nl();
                    break;
                }
            }
        } else {
            int tries = 0;
            for (uint32_t i = 0; i < mta_st.dev_count && tries < 4 && !g_stop; i++) {
                if (!g_devs[i].is_mta) continue;
                tries++;
                log_raw("GATT handshake target DEV#"); log_dec(i);
                log_raw(" "); log_mac6(g_devs[i].addr);
                log_raw(" bid="); log_dec(g_devs[i].brand_id);
                log_raw(" name=\""); log_raw(g_devs[i].name); log_raw("\""); log_nl();
                int hrc = m1_ble_handshake(&g_devs[i], &g_rng, sid16,
                                           MTA_AP_SSID, MTA_AP_PSK, mac,
                                           MTA_PORT_DEFAULT, freq_mhz, "YI M1", mta_st.file_count,
                                           &g_peer_info, &g_stop, mta_log);
                log_raw("GATT handshake rc="); log_sdec(hrc); log_nl();
                if (hrc == 0) break;
            }
        }
        g_last_offer_t0 = now_ms();
        mta_log_flush_sync();
    } else if (kind == 4) {
        int err = 0;
        if (g_srv_fd <= 0) {
            int srv = m1_tcp_listen(MTA_PORT_DEFAULT);
            log_raw("m1_tcp_listen(8443) = "); log_sdec(srv); log_nl();
            dev_log_begin("MTA");
            dev_log_str("tcp_listen(8443)="); dev_log_s32(srv);
            dev_log_end(1);
            mta_log_flush_sync();
            if (srv < 0) {
                m1_wifi_set_p2p_enable(0);
                mta_st.err = srv;
                mta_st.state = 6;
                g_worker_busy = 0;
                return;
            }
            g_srv_fd = srv + 1;
        }

        int sfd = (int)(g_srv_fd - 1);
        int wfd = (g_ws_fd > 0) ? (int)(g_ws_fd - 1) : -1;
        int maxfd = (wfd > sfd) ? wfd : sfd;
        struct m1_fd_set rfds;
        struct m1_timeval tv = {0, 100000}; /* 100 ms non-blocking slice */
        m1_fd_zero(&rfds);
        m1_fd_set(sfd, &rfds);
        if (wfd >= 0) m1_fd_set(wfd, &rfds);
        int sr = m1_select(maxfd + 1, &rfds, 0, 0, &tv, &err);

        if (sr > 0 && m1_fd_isset(sfd, &rfds)) {
            struct m1_sockaddr_in cli_sa;
            int alen = 16;
            mta_memset(&cli_sa, 0, sizeof(cli_sa));
            int cli = m1_accept(sfd, &cli_sa, &alen, &err);
            uint32_t ip = cli_sa.sin_addr;
            log_raw("accept() = "); log_sdec(cli);
            log_raw(" ip="); log_dec(ip & 0xFFu); log_ch('.');
            log_dec((ip >> 8) & 0xFFu); log_ch('.');
            log_dec((ip >> 16) & 0xFFu); log_ch('.');
            log_dec((ip >> 24) & 0xFFu);
            log_raw(" err="); log_sdec(err); log_nl();
            dev_log_begin("MTA");
            dev_log_str("accept fd="); dev_log_s32(cli);
            dev_log_str(" ip="); dev_log_u32(ip & 0xFFu); dev_log_str(".");
            dev_log_u32((ip >> 8) & 0xFFu); dev_log_str(".");
            dev_log_u32((ip >> 16) & 0xFFu); dev_log_str(".");
            dev_log_u32((ip >> 24) & 0xFFu);
            dev_log_str(" err="); dev_log_s32(err);
            dev_log_end(1);
            if (cli >= 0) {
                mta_tls_conn *tls = (g_ws_fd <= 0) ? MTA_TLS_WS : MTA_TLS_DL;
                uint32_t t0 = now_ms();
                int trc = mta_tls_accept(tls, (void *)(uintptr_t)cli, m1_tls_rd, m1_tls_wr, &g_rng);
                uint32_t tls_ms = now_ms() - t0;
                log_raw("mta_tls_accept() = "); log_sdec(trc);
                log_raw(" ms="); log_dec(tls_ms); log_nl();
                dev_log_begin("MTA");
                dev_log_str("tls_accept rc="); dev_log_s32(trc);
                dev_log_str(" ms="); dev_log_u32(tls_ms);
                dev_log_end(1);
                if (trc == 0) {
                    char hdr[768];
                    int hlen = mta_http_read_headers(tls, hdr, sizeof(hdr));
                    log_raw("HTTP hdr len="); log_sdec(hlen);
                    if (hlen <= 0) {
                        log_raw(" closed=0x"); log_hex((uint32_t)tls->closed, 6);
                    } else {
                        log_raw(" req=");
                        for (int q = 0; q < hlen && q < 64 && hdr[q] != '\r' && hdr[q] != '\n'; q++)
                            log_ch(hdr[q]);
                    }
                    log_nl();
                    if (hlen > 0 && mta_strncmp(hdr, "GET /websocket", 14) == 0) {
                        close_ws_socket();
                        g_ws_fd = cli + 1;
                        if (mta_ws_accept(tls, hdr) == 0) {
                            char msg[512];
                            int mn = mta_fmt_version_negotiation(0, 1, msg, sizeof(msg));
                            mta_ws_send_text(tls, msg, (size_t)mn);
                            g_ws_stage = 1;
                            mta_log("WS handshake + versionNegotiation sent");
                        } else {
                            close_ws_socket();
                        }
                    } else if (hlen > 0 && mta_strncmp(hdr, "GET /download", 13) == 0) {
                        mta_log("HTTP /download ZIP stream start");
                        int zrc = mta_http_send_zip(tls, g_files, (int)mta_st.file_count,
                                                    NULL, m1_file_rd, on_progress,
                                                    (uint8_t *)MTA_ZIP_BUF, MTA_ZIP_SIZE);
                        m1_file_rd_close();
                        log_raw("HTTP /download rc="); log_sdec(zrc); log_nl();
                        dev_log_begin("MTA");
                        dev_log_str("DL rc="); dev_log_s32(zrc);
                        dev_log_str(" sent="); dev_log_u32(mta_st.sent_bytes);
                        dev_log_end(1);
                        mta_tls_close(tls);
                        m1_closesocket(cli, &err);
                        g_ws_stage = 3;
                        g_dl_done_t0 = now_ms();
                    } else {
                        mta_tls_close(tls);
                        m1_closesocket(cli, &err);
                    }
                } else {
                    m1_closesocket(cli, &err);
                }
            }
            mta_log_flush_sync();
        } else if (sr > 0 && wfd >= 0 && m1_fd_isset(wfd, &rfds)) {
            char rx[512];
            int is_close = 0;
            int rlen = mta_ws_recv_text(MTA_TLS_WS, rx, sizeof(rx), &is_close);
            if (is_close || rlen < 0) {
                log_raw("WS closed rlen="); log_sdec(rlen);
                log_raw(" close="); log_sdec(is_close); log_nl();
                close_ws_socket();
                if (g_ws_stage == 3) {
                    close_sockets();
                    mta_st.state = 5;
                } else if (g_ws_stage > 0) {
                    close_sockets();
                    mta_st.state = 6;
                }
                mta_log_flush_sync();
            } else if (rlen > 0) {
                log_raw("WS RX: "); log_raw(rx); log_nl();
                dev_log_begin("MTA");
                dev_log_str("WS_RX "); dev_log_sstr(rx, 64u);
                dev_log_end(1);
                char mtype[16], mname[32];
                int mid = 0;
                const char *json = NULL;
                if (mta_ws_parse_msg(rx, mtype, sizeof(mtype), &mid,
                                     mname, sizeof(mname), &json) == 0) {
                    if (mta_strncmp(mtype, "ack", 3) == 0 &&
                        mta_strncmp(mname, "versionNegotiation", 18) == 0 &&
                        g_ws_stage == 1) {
                        char tx[512], sid16[20];
                        mta_get_sender_id16(sid16);
                        int tn = mta_fmt_send_request(1, "1001", sid16, "YI M1",
                                                      g_files, (int)mta_st.file_count,
                                                      tx, sizeof(tx));
                        if (tn > 0) {
                            mta_ws_send_text(MTA_TLS_WS, tx, (size_t)tn);
                            g_ws_stage = 2;
                            mta_log("WS TX: sendRequest sent");
                            dev_log_line("MTA", "WS_TX sendRequest", 1);
                        }
                    } else if (mta_strncmp(mtype, "action", 6) == 0 &&
                               mta_strncmp(mname, "status", 6) == 0) {
                        char ack[64];
                        int an = mta_fmt_status_ack(mid, ack, sizeof(ack));
                        if (an > 0) mta_ws_send_text(MTA_TLS_WS, ack, (size_t)an);
                        int stype = 0;
                        if (json && mta_json_get_int(json, "type", &stype) == 0) {
                            log_raw("WS status type="); log_sdec(stype); log_nl();
                            if (stype == 1) {
                                mta_log("TRANSFER COMPLETE");
                                close_sockets();
                                mta_st.state = 5;
                            } else if (stype == 3) {
                                mta_log("USER REFUSED");
                                close_sockets();
                                mta_st.err = -3;
                                mta_st.state = 6;
                            }
                        }
                    }
                }
                mta_log_flush_sync();
            }
        }
    }

    g_worker_busy = 0;
}
