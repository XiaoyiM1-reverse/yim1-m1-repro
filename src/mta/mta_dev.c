/* USB mode switcher (MSC / UVC Webcam / PTP),
 * HDMI Live View toggle, unified SD diagnostic logger (\EXT.LOG + /extlog),
 * and Wi-Fi Wireless Debug + Safe OTA HTTP endpoints. */
#include "mta_dev.h"
#include "mta_ui.h"
#include "mta_wifi.h"
#include "mta_crypto.h"
#include "../module/mod.h"

#ifndef MTA_RAM
#define MTA_RAM      0x41650000u
#endif
#ifdef EXT32PLUS
#define EXT_LOG_BUF  (MTA_RAM + 0x8800u)  /* 4 KB uncached log buffer */
#define EXT_LOG_MAX  0x1000u
#else
#define EXT_LOG_BUF  (MTA_RAM + 0xC000u)  /* 12 KB uncached log buffer (0x4165C000) */
#define EXT_LOG_MAX  0x3000u
#endif

#define OTA_BUF      0x41660000u
#define OTA_MAX      0x5A000u     /* 360 KB inside MTA_RAM (6_mta) */
#define M1PLUS_BASE  0xC15DA000u
#define M1PLUS_MAGIC 0x4C50314Du  /* "M1PL" */
#define M1PLUS_TAG   0x32662D32u  /* "2-f2" */
#define M1PLUS_F3_TAG 0x33662D33u /* "3-f3" */
#define BATTERY_MEM  MEM32(0xC14010C4)

#ifdef EXT32PLUS
#define OTA_STREAM_BUF (MTA_RAM + 0x9800u)  /* 4 KB */
#define OTA_CHUNK_SZ   4096u
#define OTA_MAX_F3     0xFD000u
#endif

typedef void (*fn_void_t)(void);
typedef int  (*fn_usb_t)(uint32_t);
typedef void (*fn_uvc_start_t)(uint32_t, uint32_t);
#define FW_UVC_PREP        ((fn_void_t)0x000E6CB0u)
#define FW_USB_START       ((fn_usb_t)0x002FE0E8u)
#define FW_USB_OPEN        ((fn_usb_t)0x000B4D00u)
#define FW_USB_STOP        ((fn_usb_t)0x002FE1A8u)
#define FW_UVC_START_ENC   ((fn_uvc_start_t)0x00015B74u)
#define FW_UVC_STOP_ENC    ((fn_void_t)0x00015990u)
#define FW_USB_PLUG_ORIG   ((fn_usb_t)0x000B1C40u)
#define FW_USB_UNPLUG_ORIG ((fn_usb_t)0x000B1CC8u)

extern s32 whole_file(char *path, const void *data, u32 n);
extern s32 file_seek(u32 *fh, u32 mode, u32 *res);

volatile uint32_t dev_usb_mode;
volatile uint32_t dev_hdmi_live;
volatile uint32_t dev_keep_wifi;

static volatile uint32_t ota_len;
static volatile uint32_t ota_commit_len;
static volatile uint32_t ota_st;   /* 0 idle, 1 saving, 2 saved, 3 error */
static char http_resp[512];
#ifdef EXT32PLUS
static u32 ota_fh[4];
static uint32_t ota_fh_open;
static volatile uint32_t ota_active;
static uint32_t ota_buf_used;
static uint32_t ota_file_pos;
static uint32_t ota_rx_sum;
static uint32_t ota_fail_stg;
static uint32_t ota_fail_fsz;
static uint32_t ota_fail_sd;
static volatile uint32_t ota_io_done;
static volatile int32_t  ota_io_rc;
static volatile uint32_t ota_io_arg;
#endif
static uint32_t ota_next_log_kb;

/* Unified \EXT.LOG ring/flush state (zero-initialized in .bss) */
static volatile uint32_t g_extlog_len;
static volatile uint32_t g_extlog_flushed;
static volatile uint32_t g_extlog_dirty;
static volatile uint32_t g_extlog_urgent;
static volatile uint32_t g_extlog_flushing;
static uint32_t g_extlog_last_flush;

static uint8_t  g_diag_inited;
static int32_t  g_prev_wst;
static uint32_t g_prev_wmem;
static uint32_t g_prev_cpu2;
static uint32_t g_prev_p2p[5];
static uint32_t g_prev_mta_st;
static uint32_t g_prev_mta_devs;
static uint32_t g_prev_mta_cnt;
static int32_t  g_prev_mta_err;
static volatile uint32_t g_uvc_nonblock;
static volatile uint32_t g_usb_nb_mode;  /* 0 inactive, 8 UVC, 5 PTP, 0x0D Vendor Bulk Debug */
static volatile uint32_t g_uvc_last_frm; /* 0 unset, 1 = 1280x720, 2 = 640x480 */
static volatile uint32_t g_uvc_streaming;
static volatile uint32_t g_uvc_want; /* 1=open, 2=stop, 3=stop+reopen (serialized on dev_diag_tick) */
static volatile uint32_t g_uvc_tx_cnt;
static volatile uint32_t g_uvc_tx_ok;
static volatile int32_t  g_uvc_tx_rc;
static volatile uint32_t g_uvc_tx_len;
static uint32_t g_prev_usb_cur;
static uint32_t g_prev_uvc_ev;
static uint32_t g_prev_uvc_enc;
static uint32_t g_prev_uvc_fsz;

/* ----------------------------------------------------------- \EXT.LOG logger */
static void extlog_ch(char c) {
    uint32_t pos = g_extlog_len;
    if (pos + 1u < EXT_LOG_MAX) {
        ((volatile char *)EXT_LOG_BUF)[pos] = c;
        ((volatile char *)EXT_LOG_BUF)[pos + 1u] = 0;
        g_extlog_len = pos + 1u;
    }
}

static void extlog_wrap_if_needed(void) {
    if (g_extlog_flushing || g_extlog_len < EXT_LOG_MAX - 512u)
        return;
    volatile char *buf = (volatile char *)EXT_LOG_BUF;
    uint32_t total = g_extlog_len;
    uint32_t cut = total >> 1;
    while (cut < total && buf[cut] != '\n') cut++;
    if (cut < total) cut++;
    else cut = total >> 1;

    static const char WRAP_HDR[] = "--- WRAP ---\r\n";
    uint32_t hlen = sizeof(WRAP_HDR) - 1u;
    uint32_t keep = total - cut;
    if (hlen + keep >= EXT_LOG_MAX - 256u) {
        keep = (EXT_LOG_MAX / 2u);
        cut = total - keep;
    }
    for (uint32_t i = 0u; i < keep; i++)
        buf[hlen + i] = buf[cut + i];
    for (uint32_t i = 0u; i < hlen; i++)
        buf[i] = WRAP_HDR[i];
    g_extlog_len = hlen + keep;
    buf[g_extlog_len] = 0;
    if (g_extlog_flushed >= cut)
        g_extlog_flushed = hlen + (g_extlog_flushed - cut);
    else
        g_extlog_flushed = hlen;
}

void dev_log_begin(const char *tag) {
    extlog_wrap_if_needed();
    extlog_ch('[');
    dev_log_u32(now_ms());
    dev_log_str("] ");
    if (tag) dev_log_str(tag);
    extlog_ch(' ');
}

void dev_log_str(const char *s) {
    if (!s) return;
    while (*s) extlog_ch(*s++);
}

void dev_log_sstr(const char *s, uint32_t max_len) {
    if (!s) return;
    for (uint32_t i = 0u; i < max_len; i++) {
        uint8_t c = (uint8_t)s[i];
        if (!c) break;
        extlog_ch((c >= 0x20u && c <= 0x7Eu) ? (char)c : '?');
    }
}

void dev_log_u32(uint32_t v) {
    char tmp[12];
    int n = 0;
    if (!v) { extlog_ch('0'); return; }
    while (v) { tmp[n++] = (char)('0' + (v % 10u)); v /= 10u; }
    while (n > 0) extlog_ch(tmp[--n]);
}

void dev_log_s32(int32_t v) {
    if (v < 0) {
        extlog_ch('-');
        dev_log_u32((uint32_t)(-(v + 1)) + 1u);
    } else {
        dev_log_u32((uint32_t)v);
    }
}

void dev_log_hex(uint32_t v) {
    static const char HX[] = "0123456789ABCDEF";
    dev_log_str("0x");
    for (int i = 7; i >= 0; i--)
        extlog_ch(HX[(v >> (i * 4)) & 0xFu]);
}

void dev_log_end(int urgent) {
    extlog_ch('\r');
    extlog_ch('\n');
    g_extlog_dirty = 1u;
    if (urgent) g_extlog_urgent = 1u;
}

void dev_log_line(const char *tag, const char *msg, int urgent) {
    dev_log_begin(tag);
    dev_log_str(msg);
    dev_log_end(urgent);
}

const void *dev_log_ptr(void) { return (const void *)EXT_LOG_BUF; }
uint32_t dev_log_size(void) { return g_extlog_len; }

int dev_sd_append_log(const char *path, const void *data, uint32_t len) {
    if (!path || !data || len == 0u) return 0;
    u32 fh[4] = {0u, 0u, 0u, 0u};
    if (file_open(fh, (char *)path, 3u) != 0)
        return whole_file((char *)path, data, len);
    u32 sz = file_size(fh);
    if (sz + len > 131072u) { /* 128 KB cap */
        file_close(fh);
        return whole_file((char *)path, data, len);
    }
    u32 sres = 0u;
    fh[1] = sz;
    fh[2] = 0u;
    file_seek(fh, 0u, &sres);
    u32 wres[2] = {0u, 0u};
    api_write(fh, data, len, wres);
    file_close(fh);
    return (wres[0] & 9u) ? -1 : 1;
}

static void ext_log_flush_worker(u32 *arg) {
    (void)arg;
    uint32_t n = g_extlog_len;
    uint32_t f = g_extlog_flushed;
    if (n > f) {
        if (dev_sd_append_log("\\EXT.LOG", (const char *)EXT_LOG_BUF + f, n - f) > 0)
            g_extlog_flushed = n;
    }
    if (g_extlog_len == n) {
        g_extlog_dirty = 0u;
        g_extlog_urgent = 0u;
    }
    g_extlog_flushing = 0u;
}

#ifdef EXT32PLUS
static int adrp_is_active(void) {
    if (MEM32(0x416D6D64u) == 0u) return 0;
    return (MEM32(0x4567A2BCu) != 0u ||
            MEM32(0x4567A380u) != 0u ||
            MEM32(0x4567A30Cu) != 0u ||
            MEM32(0x4567B6C4u) != 0u ||
            MEM32(0x4567B96Cu) != 0u) ? 1 : 0;
}
#endif

int dev_usb_unplug_hook(void);

static uint32_t dev_usb_fw_mode(uint32_t m) {
    if (m == 1u) return 8u;
    if (m == 2u) return 5u;
    if (m == 3u) return 0x0Du;
    return 4u;
}

static void dev_usb_set_product_name(void) {
    static const uint8_t name_desc[12] = {
        12u, 0x03u, 'Y', 0u, 'I', 0u, '-', 0u, 'M', 0u, '1', 0u
    };
    volatile uint8_t *s2 = (volatile uint8_t *)0xC14619E0u; /* idx 2: iProduct / IAD.iFunction / VC.iInterface */
    volatile uint8_t *s5 = (volatile uint8_t *)0xC1461B6Cu; /* idx 5: VS.iInterface */
    for (uint32_t i = 0u; i < 24u; i++) {
        uint8_t b = (i < sizeof(name_desc)) ? name_desc[i] : 0u;
        s2[i] = b;
        s5[i] = b;
    }
}

static void dev_usb_wd_disarm(void) {
    MEM32(0xC1510E8Cu) = 0u;
    MEM32(0xC1510E90u) = 0u;
    MEM32(0xC1510E94u) = 0u;
    MEM32(0xC1510E98u) = 0u;
    MEM32(0xC1510E9Cu) = 0u;
    if (dev_usb_mode == 1u || g_usb_nb_mode == 8u) {
        if (MEM32(0xC159C940u) == 0u) MEM32(0xC159C940u) = 1u;       /* bFormatIndex = 1 (MJPEG) */
        if (MEM32(0xC159C944u) == 0u) MEM32(0xC159C944u) = 0x10000u; /* dwMaxPayloadTransferSize = 64 KB */
    }
}

static void dev_stop_usb_nb(void) {
    if (!g_uvc_nonblock && MEM32(0xC146184Cu) == 0u) return;
    uint32_t fwm = g_usb_nb_mode ? g_usb_nb_mode : MEM32(0xC146184Cu);
    g_uvc_nonblock = 0u;
    g_usb_nb_mode = 0u;
    g_uvc_streaming = 0u;
    g_uvc_last_frm = 0u;
    g_uvc_tx_cnt = 0u;
    g_uvc_tx_ok = 0u;
    g_uvc_tx_rc = 0;
    g_uvc_tx_len = 0u;
    *(volatile uint8_t *)0xC14C76D7u = 0u;
    if (fwm == 8u) {
        FW_UVC_STOP_ENC();
        dly_tsk(50); /* Required by stock 0x000B48D8 before FW_USB_STOP */
    }
    if (fwm != 0u && MEM32(0xC146184Cu) != 0u)
        FW_USB_STOP(fwm);
    dev_log_begin("USB_NB");
    dev_log_str("stop m="); dev_log_u32(fwm);
    dev_log_str(" cur="); dev_log_u32(MEM32(0xC146184Cu));
    dev_log_end(1);
}

void dev_diag_tick(void) {
#ifdef EXT32PLUS
    if (adrp_is_active()) return;
#endif
    dev_apply_usb_mode();
    dev_usb_wd_disarm();
    if (g_uvc_nonblock && g_usb_nb_mode == 8u && g_uvc_streaming && MEM32(0xC140E8A8u) == 0u)
        FW_UVC_START_ENC(2u, g_uvc_last_frm ? g_uvc_last_frm : 1u);
    if (g_uvc_want == 1u) {
        g_uvc_want = 0u;
        dev_start_usb_nb();
    } else if (g_uvc_want == 2u) {
        g_uvc_want = 0u;
        dev_stop_usb_nb();
    } else if (g_uvc_want == 3u) {
        g_uvc_want = 0u;
        dev_stop_usb_nb();
        dly_tsk(100);
        dev_start_usb_nb();
    }
    int wst = m1_wifi_state();
    uint32_t wmem = MEM32(0xC1434550u);
    uint32_t cpu2 = MEM32(0xC0A02100u);
    uint32_t st2[7];
    if (cpu2 != 0u && mta_st.state >= 2 && mta_st.state <= 4) {
        m1_wifi_get_cpu2_p2p_status(st2);
    } else {
        for (int i = 0; i < 7; i++) st2[i] = 0u;
    }

    int wifi_changed = !g_diag_inited ||
                       wst != g_prev_wst ||
                       wmem != g_prev_wmem ||
                       cpu2 != g_prev_cpu2 ||
                       st2[0] != g_prev_p2p[0] ||
                       st2[1] != g_prev_p2p[1] ||
                       st2[2] != g_prev_p2p[2] ||
                       st2[3] != g_prev_p2p[3] ||
                       st2[4] != g_prev_p2p[4];

    if (wifi_changed) {
        char mac[18];
        m1_wifi_get_mac_str(mac);
        dev_log_begin("WIFI");
        dev_log_str("st="); dev_log_s32(wst);
        dev_log_str(" prev="); dev_log_s32(g_diag_inited ? g_prev_wst : -1);
        dev_log_str(" wmem="); dev_log_hex(wmem);
        dev_log_str(" ssid="); dev_log_sstr((const char *)0xC1434554u, 32u);
        dev_log_str(" mac="); dev_log_str(mac);
        dev_log_str(" cpu2="); dev_log_hex(cpu2);
        dev_log_str(" p2p="); dev_log_hex(st2[0]);
        dev_log_str("/"); dev_log_u32(st2[1]);
        dev_log_str("/"); dev_log_s32((int32_t)st2[2]);
        dev_log_str("/"); dev_log_s32((int32_t)st2[3]);
        dev_log_str("/"); dev_log_s32((int32_t)st2[4]);
        dev_log_end(1);

        g_prev_wst = wst;
        g_prev_wmem = wmem;
        g_prev_cpu2 = cpu2;
        for (int i = 0; i < 5; i++) g_prev_p2p[i] = st2[i];
    }

    if (!g_diag_inited ||
        mta_st.state != g_prev_mta_st ||
        mta_st.dev_count != g_prev_mta_devs ||
        mta_st.mta_count != g_prev_mta_cnt ||
        mta_st.err != g_prev_mta_err) {
        dev_log_begin("MTA");
        dev_log_str("st="); dev_log_u32(mta_st.state);
        dev_log_str(" devs="); dev_log_u32(mta_st.dev_count);
        dev_log_str(" mta="); dev_log_u32(mta_st.mta_count);
        dev_log_str(" err="); dev_log_s32(mta_st.err);
        dev_log_str(" sent="); dev_log_u32(mta_st.sent_bytes);
        dev_log_end(0);

        g_prev_mta_st = mta_st.state;
        g_prev_mta_devs = mta_st.dev_count;
        g_prev_mta_cnt = mta_st.mta_count;
        g_prev_mta_err = mta_st.err;
    }

    g_diag_inited = 1u;

    {
        uint32_t ucur = MEM32(0xC146184Cu);
        if (ucur == 8u || g_uvc_nonblock) {
            uint32_t uev = MEM32(0xC159C8E4u);
            uint32_t uenc = MEM32(0xC140E8A8u);
            uint32_t ufsz = MEM32(0xC140E894u);
            if (ucur != g_prev_usb_cur || uev != g_prev_uvc_ev ||
                uenc != g_prev_uvc_enc || (ufsz != 0u) != (g_prev_uvc_fsz != 0u)) {
                dev_log_begin("UVC");
                dev_log_str("cur="); dev_log_u32(ucur);
                dev_log_str(" rtp="); dev_log_u32(MEM32(0xC159C90Cu));
                dev_log_str(" ev="); dev_log_hex(MEM32(0xC159C8E0u));
                dev_log_str("/"); dev_log_u32(uev);
                dev_log_str(" enc="); dev_log_hex(uenc);
                dev_log_str(" st="); dev_log_u32(MEM32(0xC140E884u));
                dev_log_str(" w="); dev_log_u32(MEM32(0xC140E8ACu));
                dev_log_str(" fsz="); dev_log_u32(ufsz);
                dev_log_str(" cnt="); dev_log_u32(MEM32(0xC14E10B4u));
                dev_log_end(1);
                g_prev_usb_cur = ucur;
                g_prev_uvc_ev = uev;
                g_prev_uvc_enc = uenc;
                g_prev_uvc_fsz = ufsz;
            }
        }
    }

#ifdef EXT32PLUS
    if (ota_active || ota_fh_open || ota_st == 1u || g_usb_nb_mode == 4u) return;
#else
    if (ota_st == 1u || g_usb_nb_mode == 4u) return;
#endif
    if (g_extlog_dirty && !g_extlog_flushing) {
        uint32_t now = now_ms();
        uint32_t elapsed = now - g_extlog_last_flush;
        uint32_t thresh = g_extlog_urgent ? 300u : 1500u;
        if (elapsed >= thresh) {
            g_extlog_flushing = 1u;
            g_extlog_last_flush = now;
            u32 a = 0u;
            file_job(ext_log_flush_worker, &a, 4);
        }
    }
}

/* ----------------------------------------------------------- USB / UVC */
void dev_apply_usb_mode(void) {
    uint8_t want = 0u; /* 0 = MSC */
    if (dev_usb_mode == 1u) want = 3u;      /* Official UVC */
    else if (dev_usb_mode == 2u) want = 1u; /* Official PTP */
    else if (dev_usb_mode == 3u) want = 1u; /* Vendor Debug fallback byte */
    volatile uint8_t *reg = (volatile uint8_t *)0xC1401178u;
    volatile uint8_t *reg2 = (volatile uint8_t *)0xC14C8DF8u;
    if (*reg != want || *reg2 != want) {
        *reg = want;
        *reg2 = want;
        dev_log_begin("USB");
        dev_log_str("reg 0xC1401178/C14C8DF8 -> "); dev_log_u32(want);
        dev_log_str(" mode="); dev_log_u32(dev_usb_mode);
        dev_log_end(1);
    }
}

uint32_t dev_usb_select(uint32_t orig_byte) {
    uint32_t ret = orig_byte;
    if (dev_usb_mode == 1u) ret = 3u;       /* Official UVC */
    else if (dev_usb_mode == 2u) ret = 1u;  /* Official PTP */
    else if (dev_usb_mode == 3u) ret = 1u;  /* Vendor Debug fallback byte */
    dev_log_begin("USB");
    dev_log_str("sel orig="); dev_log_u32(orig_byte);
    dev_log_str(" mode="); dev_log_u32(dev_usb_mode);
    dev_log_str(" -> "); dev_log_u32(ret);
    dev_log_end(1);
    return ret;
}

__asm__(
    ".text\n"
    ".global usb_sel_v\n"
    "usb_sel_v:\n"
    "  ldrb r0, [r3, #0xc]\n"
    "  push {r1-r3, r12, lr}\n"
    "  bl dev_usb_select\n"
    "  pop {r1-r3, r12, lr}\n"
    "  bx lr\n"
);

uint32_t dev_uvc_is_nonblock(void) {
    return g_uvc_nonblock;
}

void dev_start_usb_nb(void) {
    uint32_t fwm = dev_usb_fw_mode(dev_usb_mode);
    if (!fwm) return;
    if (g_uvc_nonblock && g_usb_nb_mode == fwm && MEM32(0xC146184Cu) == fwm)
        return;
    dev_apply_usb_mode();
    g_uvc_nonblock = 1u;
    g_usb_nb_mode = fwm;
    g_uvc_streaming = 0u;
    g_uvc_last_frm = 0u;
    g_uvc_tx_cnt = 0u;
    g_uvc_tx_ok = 0u;
    g_uvc_tx_rc = 0;
    g_uvc_tx_len = 0u;
    *(volatile uint8_t *)0xC14C76D7u = 1u;
    dev_usb_wd_disarm();
    int rc = FW_USB_OPEN(fwm);
    dev_usb_set_product_name();
    dev_usb_wd_disarm();
    dev_log_begin("USB_NB");
    dev_log_str("open m="); dev_log_u32(fwm);
    dev_log_str(" rc="); dev_log_s32(rc);
    dev_log_str(" cur="); dev_log_u32(MEM32(0xC146184Cu));
    dev_log_end(1);
}

void dev_start_uvc_live(void) {
    dev_usb_mode = 1u;
    dev_start_usb_nb();
}

int dev_usb_plug_hook(void) {
    if (dev_usb_mode <= 3u) {
        *(volatile uint8_t *)0xC14C76D7u = 1u;
        dev_usb_wd_disarm();
        g_uvc_want = 1u;
        dev_log_begin("USB_NB");
        dev_log_str("plug_defer mode="); dev_log_u32(dev_usb_mode);
        dev_log_end(1);
        return 1;
    }
    return 0;
}

int dev_usb_unplug_hook(void) {
    g_uvc_want = 2u;
    dev_log_line("USB_NB", "unplug_defer", 1);
    return 1;
}

int dev_usb_ui_hook(const uint32_t *ev) {
    uint32_t id = ev ? ev[0] : 0u;
    if (id == 0x10090u || id == 0x10091u) {
        dev_usb_wd_disarm();
        uint32_t want_fwm = dev_usb_fw_mode(dev_usb_mode);
        if (id == 0x10090u && want_fwm != 0u && MEM32(0xC146184Cu) != want_fwm && g_uvc_want == 0u)
            g_uvc_want = 1u;
        else if (id == 0x10091u && g_uvc_nonblock)
            g_uvc_want = 2u;
        dev_log_begin("USB_NB");
        dev_log_str("skip_usb_ui ev="); dev_log_hex(id);
        dev_log_end(1);
        return 1;
    }
    return 0;
}

int dev_usb_block_1d00(uint32_t mode_arg) {
    /* mode_arg == 2 is Wi-Fi connected page; mode_arg == 1 or 3 is "USB 数据通讯中" */
    return (mode_arg != 2u) ? 1 : 0;
}

int dev_usb_block_banner(void) {
    return 1;
}

int dev_usb_block_pgsw(uint32_t ctx, uint32_t page_id) {
    (void)ctx;
    if (page_id == 0x1D01u || page_id == 0x1D02u)
        return 1;
    if (page_id == 0x1D00u && MEM32(0xC15579E0u) != 2u)
        return 1;
    return 0;
}

void dev_wifi_stop_guard(void) {
    if (!dev_keep_wifi)
        ((void (*)(void))0x001639ECu)();
}

void dev_wifi_sess_guard(void) {
    if (!dev_keep_wifi)
        ((void (*)(void))0x00162624u)();
}

static uint32_t rd_le32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void wr_le32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

#define UVC_MAX_FRAME_SZ 0x0001FC00u

static void dev_uvc_wake_bulk_tx(void) {
    if (MEM32(0xC15B6180u) == 1u) { /* 0x0042CA54 Bulk TX active lock */
        uint32_t flgid = MEM32(0xC159C314u);
        if (flgid) ((int (*)(uint32_t, uint32_t))0x001957ECu)(flgid, 0x40u);
    }
    ((void (*)(uint32_t))0x002ED3C4u)(1u);
}

int dev_uvc_tx_hook(void *buf, uint32_t len) {
    if (!g_uvc_streaming) {
        dly_tsk(20);
        return 0;
    }
    if (!buf || len == 0u || len > UVC_MAX_FRAME_SZ) return 0;
    int ready = 0;
    for (int i = 0; i < 10; i++) {
        if ((MEM32(0x21000148u) & (1u << 16)) != 0u) {
            ready = 1;
            break;
        }
        dly_tsk(2);
    }
    if (!ready) {
        g_uvc_tx_rc = -11;
        return 0;
    }
    g_uvc_tx_cnt++;
    g_uvc_tx_len = len;
    MEM32(0xC159C33Cu) = 0u; /* Clear HS CLEAR_FEATURE(ENDPOINT_HALT) -6 flag on EP1 */
    if (g_uvc_tx_cnt == 1u && len >= 16u) {
        const uint8_t *b = (const uint8_t *)buf;
        dev_log_begin("UVC_F1");
        dev_log_str("len="); dev_log_u32(len);
        dev_log_str(" h0="); dev_log_hex(rd_le32(b));
        dev_log_str(" h1="); dev_log_hex(rd_le32(b + 4));
        dev_log_str(" h2="); dev_log_hex(rd_le32(b + 8));
        dev_log_str(" h3="); dev_log_hex(rd_le32(b + 12));
        dev_log_end(1);
    }
    int rc = ((int (*)(void *, uint32_t, uint32_t, uint32_t, uint32_t))0x0042CA54u)(buf, len, 0u, 0u, 0u);
    g_uvc_tx_rc = rc;
    if (rc == 0) g_uvc_tx_ok++;
    return rc;
}

void dev_uvc_cfgdesc_hook(uint8_t *buf, uint32_t *out_len, uint32_t desc_type) {
    ((void (*)(uint8_t *, uint32_t *, uint32_t))0x0030BBF0u)(buf, out_len, desc_type);
    dev_usb_set_product_name();
    if (buf && out_len && *out_len == 156u &&
        buf[0] == 9u && buf[1] == 2u &&
        buf[100] == 11u && buf[101] == 0x24u && buf[102] == 6u) {
        /* Shift 7-byte Bulk EP 0x81 descriptor from [149..155] to [187..193] */
        for (int i = 6; i >= 0; i--)
            buf[187 + i] = buf[149 + i];
        /* Duplicate 38-byte VS_FRAME_MJPEG #1 ([111..148]) to #2 ([149..186]) */
        uint8_t *f2 = buf + 149;
        for (uint32_t i = 0u; i < 38u; i++)
            f2[i] = buf[111u + i];
        f2[3] = 2u;                   /* bFrameIndex = 2 */
        f2[5] = 0x80u; f2[6] = 0x02u; /* wWidth = 640 */
        f2[7] = 0xE0u; f2[8] = 0x01u; /* wHeight = 480 */
        wr_le32(f2 + 9,  0x00E10000u);/* dwMinBitRate */
        wr_le32(f2 + 13, 0x01C20000u);/* dwMaxBitRate */
        wr_le32(f2 + 17, UVC_MAX_FRAME_SZ); /* dwMaxVideoFrameBufferSize */
        buf[104] = 2u;                /* VS_FORMAT_MJPEG.bNumFrameDescriptors = 2 */
        buf[90]  = 101u; buf[91] = 0u;/* VS_INPUT_HEADER.wTotalLength = 101 */
        buf[2]   = 194u; buf[3]  = 0u;/* CONFIG.wTotalLength = 194 */
        *out_len = 194u;
    }
}

int dev_usb_setup_hook(uint8_t *s) {
    int rc = ((int (*)(uint8_t *))0x002ECD00u)(s);
    if (g_uvc_nonblock && s) {
        if (g_usb_nb_mode == 8u && s[0] == 0x02u && s[1] == 0x01u && s[4] == 0x81u) {
            g_uvc_streaming = 0u;
            dev_uvc_wake_bulk_tx();
        }
        if (!(s[0] == 0x80u && s[1] == 0x06u)) {
            dev_log_begin("STP");
            dev_log_hex(rd_le32(s));
            dev_log_str(" ");
            dev_log_hex(rd_le32(s + 4));
            dev_log_end(1);
        }
    }
    return rc;
}

int dev_uvc_ep0_hook(const uint8_t *setup, uint8_t *buf) {
    uint32_t req = setup ? setup[1] : 0u;
    uint32_t wval = setup ? ((uint32_t)setup[2] | ((uint32_t)setup[3] << 8)) : 0u;
    uint32_t widx = setup ? ((uint32_t)setup[4] | ((uint32_t)setup[5] << 8)) : 0u;
    if (setup && widx == 1u && wval == 0x0100u && req == 1u) {
        g_uvc_streaming = 0u;
        dev_uvc_wake_bulk_tx();
    }
    if (setup && widx == 1u && wval == 0x0200u && req == 1u && buf) {
        if (rd_le32(buf + 22) == 0u) wr_le32(buf + 22, UVC_MAX_FRAME_SZ);
        if (buf[3] != 0u && g_uvc_last_frm != 0u && buf[3] != g_uvc_last_frm &&
            MEM32(0xC140E8A8u) != 0u) {
            g_uvc_streaming = 0u;
            dev_uvc_wake_bulk_tx();
            FW_UVC_STOP_ENC();
            MEM32(0xC159C8E4u) = 1u;
        }
    }
    int rc = ((int (*)(const uint8_t *, uint8_t *))0x0030B824u)(setup, buf);
    if (!setup) return rc;
    if (widx == 1u && wval == 0x0200u && req == 1u && buf && rc >= 0) {
        g_uvc_last_frm = buf[3];
        g_uvc_streaming = 1u;
    }
    if (widx == 1u && (wval == 0x0100u || wval == 0x0200u) && buf && (req == 1u || req >= 0x81u)) {
        if (req >= 0x81u && rc >= 26) {
            wr_le32(buf + 18, UVC_MAX_FRAME_SZ);
            wr_le32(buf + 22, UVC_MAX_FRAME_SZ);
            if (rc >= 34) buf[30] = 0x03u; /* FID + EOF; preserve bPreferedVersion/Min/Max at [31..33] */
        }
        dev_log_begin("EP0");
        dev_log_str("r="); dev_log_hex(req);
        dev_log_str(" v="); dev_log_hex(wval);
        dev_log_str(" rc="); dev_log_s32(rc);
        dev_log_str(" "); dev_log_hex(rd_le32(buf));
        dev_log_str(" "); dev_log_u32(rd_le32(buf + 4));
        dev_log_str(" "); dev_log_hex(rd_le32(buf + 22));
        dev_log_end(1);
    }
    return rc;
}

__asm__(
    ".text\n"
    ".global usb_plug_v\n"
    "usb_plug_v:\n"
    "  push {r0-r3, r12, lr}\n"
    "  bl dev_usb_plug_hook\n"
    "  cmp r0, #0\n"
    "  pop {r0-r3, r12, lr}\n"
    "  bxne lr\n"
    "  push {r4, lr}\n"
    "  ldr pc, =0x000B1C44\n"

    ".global usb_unplug_v\n"
    "usb_unplug_v:\n"
    "  push {r0-r3, r12, lr}\n"
    "  bl dev_usb_unplug_hook\n"
    "  cmp r0, #0\n"
    "  pop {r0-r3, r12, lr}\n"
    "  bxne lr\n"
    "  push {r4, lr}\n"
    "  ldr pc, =0x000B1CCC\n"

    ".global usb_ui_v\n"
    "usb_ui_v:\n"
    "  push {r0-r3, r12, lr}\n"
    "  bl dev_usb_ui_hook\n"
    "  cmp r0, #0\n"
    "  pop {r0-r3, r12, lr}\n"
    "  bxne lr\n"
    "  push {r0, r1, r4, lr}\n"
    "  ldr pc, =0x00150AB0\n"

    ".global usb_1d00_v\n"
    "usb_1d00_v:\n"
    "  push {r0-r3, r12, lr}\n"
    "  bl dev_usb_block_1d00\n"
    "  cmp r0, #0\n"
    "  pop {r0-r3, r12, lr}\n"
    "  movne r0, #0\n"
    "  bxne lr\n"
    "  push {r4, r5, r6, lr}\n"
    "  ldr pc, =0x001862D8\n"

    ".global usb_pgsw_v\n"
    "usb_pgsw_v:\n"
    "  push {r0-r3, r12, lr}\n"
    "  bl dev_usb_block_pgsw\n"
    "  cmp r0, #0\n"
    "  pop {r0-r3, r12, lr}\n"
    "  movne r0, #0\n"
    "  bxne lr\n"
    "  push {r4, r5, r6, r7, lr}\n"
    "  ldr pc, =0x00149310\n"

    ".global usb_banner_v\n"
    "usb_banner_v:\n"
    "  push {r0-r3, r12, lr}\n"
    "  bl dev_usb_block_banner\n"
    "  cmp r0, #0\n"
    "  pop {r0-r3, r12, lr}\n"
    "  bxne lr\n"
    "  push {r0, r1, lr}\n"
    "  ldr pc, =0x00150A84\n"
    ".ltorg\n"
);

uint32_t dev_usb_override(uint32_t orig_mode) {
    uint32_t m = dev_usb_mode;
    uint32_t ret = orig_mode;
    if (m == 1u) {
        /* Save 12-byte physical key mask at 0xC09B55DC, run official UVC prep, restore keys */
        volatile uint8_t *km = (volatile uint8_t *)0xC09B55DCu;
        uint8_t saved[12];
        for (int i = 0; i < 12; i++) saved[i] = km[i];
        FW_UVC_PREP();
        for (int i = 0; i < 12; i++) km[i] = saved[i];
        ret = 0x12u;  /* Official UVC streaming mode (0x000E6FFC / 0x000E728C -> 0x002FE0E8) */
    } else if (m == 2u) {
        ret = 5u;     /* Official PTP mode (full USB control callback) */
    }
    dev_log_begin("USB");
    dev_log_str("plug orig="); dev_log_u32(orig_mode);
    dev_log_str(" mode="); dev_log_u32(m);
    dev_log_str(" ret="); dev_log_u32(ret);
    dev_log_end(1);
    return ret;
}

__asm__(
    ".text\n"
    ".global usb_mode_v\n"
    "usb_mode_v:\n"
    "  push {r1-r3, r12, lr}\n"
    "  bl dev_usb_override\n"
    "  pop {r1-r3, r12, lr}\n"
    "  b usb_start\n"
);

uint32_t dev_photo_msg_filter(uint32_t id) {
    if (id == 0x100B0u || id == 0x100B1u || id == 0x100C0u) {
        uint32_t sup = dev_hdmi_live ? 1u : 0u;
        dev_log_begin("HDMI");
        dev_log_str("ev="); dev_log_hex(id);
        dev_log_str(" live="); dev_log_u32(dev_hdmi_live);
        dev_log_str(sup ? " SUPPRESS" : " PASS");
        dev_log_end(1);
        return sup;
    }
    return 0u;
}

/* ----------------------------------------------------------- HTTP helpers */
static void send_text(uint32_t handle, const void *body, uint32_t len, uint32_t type) {
    u32 b[6];
    b[0] = handle;
    b[1] = (u32)body;
    b[2] = len;
    b[3] = type;   /* 0=html, 1=text/plain, 4=json */
    b[4] = 200;
    b[5] = 0x55A8; /* mov r0, #1; bx lr */
    http_send(b);
}

static void rsp_ch(size_t *p, char c) {
    if (*p + 1 < sizeof(http_resp)) { http_resp[(*p)++] = c; http_resp[*p] = 0; }
}
static void rsp_str(size_t *p, const char *s) {
    while (*s) rsp_ch(p, *s++);
}
static void rsp_u32(size_t *p, uint32_t v) {
    char tmp[12]; int n = 0;
    if (!v) { rsp_ch(p, '0'); return; }
    while (v) { tmp[n++] = (char)('0' + (v % 10u)); v /= 10u; }
    while (n > 0) rsp_ch(p, tmp[--n]);
}

static const char *query_param(const char *q, const char *key) {
    size_t kl = mta_strlen(key);
    while (*q) {
        if (mta_strncmp(q, key, kl) == 0 && q[kl] == '=')
            return q + kl + 1;
        while (*q && *q != '&') q++;
        if (*q == '&') q++;
    }
    return NULL;
}

static uint32_t parse_u32(const char *s) {
    uint32_t v = 0;
    while (*s >= '0' && *s <= '9') { v = v * 10u + (uint32_t)(*s - '0'); s++; }
    return v;
}

#ifdef EXT32PLUS
static void ota_close_fh_inner(void) {
    if (ota_fh_open) {
        file_close(ota_fh);
        ota_fh_open = 0u;
    }
}

static int ota_flush_tmp_inner(void) {
    if (ota_buf_used == 0u) return 0;
    if (ota_file_pos == 0u) {
        if (whole_file("\\M1PLUS.TMP", (const void *)OTA_STREAM_BUF, ota_buf_used) != 1)
            return -1;
        mta_memset(ota_fh, 0, sizeof(ota_fh));
        if (file_open(ota_fh, "\\M1PLUS.TMP", 3u) != 0)
            return -1;
        ota_fh_open = 1u;
        {
            u32 sres = 0u;
            ota_fh[1] = ota_buf_used;
            ota_fh[2] = 0u;
            file_seek(ota_fh, 0u, &sres);
        }
    } else {
        u32 res[2] = {0u, 0u};
        if (!ota_fh_open) return -1;
        api_write(ota_fh, (const void *)OTA_STREAM_BUF, ota_buf_used, res);
        if ((res[0] & 9u) || ota_fh[3] != ota_buf_used)
            return -1;
    }
    ota_file_pos += ota_buf_used;
    ota_buf_used = 0u;
    return 0;
}

static int validate_m1plus_tmp_inner(uint32_t len) {
    ota_fail_stg = 0u;
    ota_fail_fsz = 0u;
    ota_fail_sd = 0u;
    if (ota_flush_tmp_inner() != 0) {
        ota_fail_stg = 1u;
        ota_close_fh_inner();
        return 0;
    }
    ota_close_fh_inner();
    if (len < 64u || len > OTA_MAX_F3 || (len & 3u) != 0u) {
        ota_fail_stg = 2u;
        return 0;
    }

    u32 fh[4] = {0u, 0u, 0u, 0u};
    if (file_open(fh, "\\M1PLUS.TMP", 0u) != 0) {
        ota_fail_stg = 3u;
        return 0;
    }
    ota_fail_fsz = file_size(fh);
    if (ota_fail_fsz != len) {
        ota_fail_stg = 4u;
        file_close(fh);
        return 0;
    }

    uint32_t pos = 0u;
    uint32_t sum = 0u;
    uint32_t pre_off = 0u;
    int saw_f3_tag = 0;
    int hdr_ok = 0;

    while (pos < len) {
        uint32_t want = len - pos;
        if (want > OTA_CHUNK_SZ) want = OTA_CHUNK_SZ;
        file_read(fh, (void *)OTA_STREAM_BUF, want);
        if (fh[3] != want) {
            ota_fail_stg = 5u;
            file_close(fh);
            return 0;
        }
        const uint32_t *w = (const uint32_t *)OTA_STREAM_BUF;
        if (pos == 0u) {
            uint32_t entry = w[4];
            if (w[0] != M1PLUS_MAGIC || w[1] != 1u || w[2] != len ||
                w[3] != M1PLUS_BASE || w[6] != M1PLUS_TAG ||
                entry < M1PLUS_BASE + 0x20u || entry >= M1PLUS_BASE + len ||
                (entry & 3u) != 0u) {
                ota_fail_stg = 6u;
                file_close(fh);
                return 0;
            }
            pre_off = (entry - M1PLUS_BASE) - 4u;
            hdr_ok = 1;
        }
        if (hdr_ok && pre_off >= pos && pre_off + 4u <= pos + want) {
            uint32_t idx = (pre_off - pos) >> 2;
            if (w[idx] == M1PLUS_F3_TAG) saw_f3_tag = 1;
        }
        uint32_t nwords = want >> 2;
        for (uint32_t i = 0u; i < nwords; i++) sum += w[i];
        pos += want;
    }
    file_close(fh);
    ota_fail_sd = sum;
    if (!hdr_ok || !saw_f3_tag) { ota_fail_stg = 7u; return 0; }
    if (sum != 0u) { ota_fail_stg = 8u; return 0; }
    return 1;
}

static void ota_io_worker(u32 *arg) {
    u32 op = arg ? *arg : 0u;
    int rc = -1;
    if (op == 1u) { ota_close_fh_inner(); rc = 0; }
    else if (op == 2u) { rc = ota_flush_tmp_inner(); }
    else if (op == 3u) { rc = validate_m1plus_tmp_inner(ota_io_arg); }
    ota_io_rc = rc;
    ota_io_done = 1u;
}

static int ota_io_run(u32 op, uint32_t arg_val) {
    ota_io_arg = arg_val;
    ota_io_done = 0u;
    ota_io_rc = -1;
    file_job(ota_io_worker, &op, 4);
    for (int i = 0; i < 600 && !ota_io_done; i++) dly_tsk(5);
    return ota_io_done ? (int)ota_io_rc : -1;
}

static void ota_close_fh(void) {
    if (ota_fh_open) (void)ota_io_run(1u, 0u);
}

static int ota_flush_tmp(void) {
    if (ota_buf_used == 0u) return 0;
    return ota_io_run(2u, 0u);
}

static int validate_m1plus_tmp(uint32_t len) {
    return (ota_io_run(3u, len) == 1) ? 1 : 0;
}

static void ota_commit_tmp_worker(u32 *arg) {
    (void)arg;
    uint32_t len = ota_commit_len;
    u32 src[4] = {0u, 0u, 0u, 0u};
    u32 dst[4] = {0u, 0u, 0u, 0u};
    uint32_t pos = 0u;
    int dst_open = 0;
    int ok = 1;

    if (file_open(src, "\\M1PLUS.TMP", 0u) != 0) {
        ota_st = 3u;
        ota_active = 0u;
        dev_log_line("OTA", "save fail open_tmp", 1);
        return;
    }
    while (pos < len) {
        uint32_t want = len - pos;
        if (want > OTA_CHUNK_SZ) want = OTA_CHUNK_SZ;
        file_read(src, (void *)OTA_STREAM_BUF, want);
        if (src[3] != want) { ok = 0; break; }
        if (pos == 0u) {
            if (whole_file("\\M1PLUS.BIN", (const void *)OTA_STREAM_BUF, want) != 1) {
                ok = 0; break;
            }
            if (want < len) {
                mta_memset(dst, 0, sizeof(dst));
                if (file_open(dst, "\\M1PLUS.BIN", 3u) != 0) { ok = 0; break; }
                dst_open = 1;
                {
                    u32 sres = 0u;
                    dst[1] = want;
                    dst[2] = 0u;
                    file_seek(dst, 0u, &sres);
                }
            }
        } else {
            u32 res[2] = {0u, 0u};
            api_write(dst, (const void *)OTA_STREAM_BUF, want, res);
            if ((res[0] & 9u) || dst[3] != want) { ok = 0; break; }
        }
        pos += want;
    }
    if (dst_open) file_close(dst);
    file_close(src);
    ota_st = ok ? 2u : 3u;
    ota_active = 0u;
    dev_log_begin("OTA");
    dev_log_str(ok ? "save ok len=" : "save fail len=");
    dev_log_u32(len);
    dev_log_str(" st="); dev_log_u32(ota_st);
    dev_log_end(1);
}
#else
static void ota_save_worker(u32 *arg) {
    (void)arg;
    uint32_t len = ota_commit_len;
    s32 rc = whole_file("\\M1PLUS.BIN", (const void *)OTA_BUF, len);
    ota_st = (rc == 1) ? 2u : 3u;
    dev_log_begin("OTA");
    dev_log_str(ota_st == 2u ? "save ok len=" : "save fail len=");
    dev_log_u32(len);
    dev_log_str(" rc="); dev_log_s32(rc);
    dev_log_end(1);
}

static int validate_m1plus(uint32_t len) {
    if (len < 64u || len > OTA_MAX || (len & 3u) != 0u) return 0;
    const volatile uint32_t *w = (const volatile uint32_t *)OTA_BUF;
    if (w[0] != M1PLUS_MAGIC) return 0;
    if (w[1] != 1u) return 0;
    if (w[2] != len) return 0;
    if (w[3] != M1PLUS_BASE) return 0;
    if (w[6] != M1PLUS_TAG) return 0;
    uint32_t sum = 0;
    uint32_t nwords = len >> 2;
    for (uint32_t i = 0; i < nwords; i++) sum += w[i];
    return sum == 0u;
}
#endif

int32_t dev_http_request(uint32_t handle, const char *uri) {
    if (mta_strcmp(uri, "/log") == 0) {
        dev_log_line("HTTP", "/log", 0);
        uint32_t sz = mta_log_size();
        if (sz > 0) send_text(handle, mta_log_ptr(), sz, 1);
        else send_text(handle, "EMPTY\n", 6, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/extlog") == 0) {
        uint32_t sz = dev_log_size();
        if (sz > 0) send_text(handle, dev_log_ptr(), sz, 1);
        else send_text(handle, "EMPTY\n", 6, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/sdlog") == 0) {
#ifdef EXT32PLUS
        if (ota_active || ota_fh_open || ota_st == 1u) {
            send_text(handle, "busy\n", 5, 1);
            return 1;
        }
        uint8_t *rbuf = (uint8_t *)OTA_STREAM_BUF;
#else
        if (ota_st == 1u) {
            send_text(handle, "busy\n", 5, 1);
            return 1;
        }
        uint8_t *rbuf = (uint8_t *)OTA_BUF;
#endif
        u32 fh[4] = {0u, 0u, 0u, 0u};
        if (file_open(fh, "\\EXT.LOG", 0u) != 0) {
            send_text(handle, "no EXT.LOG\n", 11, 1);
            return 1;
        }
        u32 fsz = file_size(fh);
        if (fsz > 4096u) {
            u32 res = 0u;
            fh[1] = fsz - 4096u;
            fh[2] = 0u;
            file_seek(fh, 0u, &res);
        }
        file_read(fh, rbuf, 4096u);
        uint32_t got = fh[3];
        file_close(fh);
        if (got > 0u) send_text(handle, rbuf, got, 1);
        else send_text(handle, "no EXT.LOG\n", 11, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/radio") == 0) {
#ifdef EXT32PLUS
        if (ota_fh_open || ota_st == 1u) {
            send_text(handle, "no M1RADIO.TXT\n", 15, 1);
            return 1;
        }
        uint8_t *rbuf = (uint8_t *)OTA_STREAM_BUF;
#else
        if (ota_st == 1u) {
            send_text(handle, "no M1RADIO.TXT\n", 15, 1);
            return 1;
        }
        uint8_t *rbuf = (uint8_t *)OTA_BUF;
#endif
        u32 fh[4] = {0u, 0u, 0u, 0u};
        if (file_open(fh, "\\M1RADIO.TXT", 0u) != 0) {
            send_text(handle, "no M1RADIO.TXT\n", 15, 1);
            return 1;
        }
        u32 fsz = file_size(fh);
        if (fsz > 4096u) {
            u32 res = 0u;
            fh[1] = fsz - 4096u;
            fh[2] = 0u;
            file_seek(fh, 0u, &res);
        }
        file_read(fh, rbuf, 4096u);
        uint32_t got = fh[3];
        file_close(fh);
        if (got > 0u) send_text(handle, rbuf, got, 1);
        else send_text(handle, "no M1RADIO.TXT\n", 15, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/status") == 0) {
        dev_log_line("HTTP", "/status", 0);
        size_t p = 0; http_resp[0] = 0;
        rsp_str(&p, "{\"usb\":"); rsp_u32(&p, dev_usb_mode);
        rsp_str(&p, ",\"usb_reg\":"); rsp_u32(&p, *(volatile uint8_t *)0xC1401178u);
        rsp_str(&p, ",\"hdmi\":"); rsp_u32(&p, dev_hdmi_live);
        rsp_str(&p, ",\"mta\":"); rsp_u32(&p, mta_st.state);
        rsp_str(&p, ",\"devs\":"); rsp_u32(&p, mta_st.dev_count);
        rsp_str(&p, ",\"mta_cnt\":"); rsp_u32(&p, mta_st.mta_count);
        rsp_str(&p, ",\"bat\":"); rsp_u32(&p, BATTERY_MEM);
        rsp_str(&p, ",\"wifi\":"); rsp_u32(&p, (uint32_t)m1_wifi_state());
        rsp_str(&p, ",\"ota\":"); rsp_u32(&p, ota_len);
        rsp_str(&p, ",\"ota_st\":"); rsp_u32(&p, ota_st);
        rsp_str(&p, ",\"usb_cur\":"); rsp_u32(&p, MEM32(0xC146184Cu));
        rsp_str(&p, ",\"uvc_nb\":"); rsp_u32(&p, g_uvc_nonblock);
        rsp_str(&p, ",\"usb_nb_m\":"); rsp_u32(&p, g_usb_nb_mode);
        rsp_str(&p, ",\"uvc_frm\":"); rsp_u32(&p, g_uvc_last_frm);
        rsp_str(&p, ",\"uvc_rtp\":"); rsp_u32(&p, MEM32(0xC159C90Cu));
        rsp_str(&p, ",\"uvc_ev\":"); rsp_u32(&p, MEM32(0xC159C8E4u));
        rsp_str(&p, ",\"uvc_enc\":"); rsp_u32(&p, MEM32(0xC140E8A8u));
        rsp_str(&p, ",\"uvc_fsz\":"); rsp_u32(&p, MEM32(0xC140E894u));
        rsp_str(&p, ",\"uvc_cnt\":"); rsp_u32(&p, MEM32(0xC14E10B4u));
        rsp_str(&p, ",\"usb_conn\":"); rsp_u32(&p, MEM32(0xC159C7CCu));
        rsp_str(&p, ",\"uvc_t1\":"); rsp_u32(&p, MEM32(0xC1510E90u));
        rsp_str(&p, ",\"uvc_st\":"); rsp_u32(&p, *(volatile uint8_t *)0xC159C8E0u);
        rsp_str(&p, ",\"uvc_mps\":"); rsp_u32(&p, MEM32(0xC159C944u));
        rsp_str(&p, ",\"tx_n\":"); rsp_u32(&p, g_uvc_tx_cnt);
        rsp_str(&p, ",\"tx_ok\":"); rsp_u32(&p, g_uvc_tx_ok);
        rsp_str(&p, ",\"tx_rc\":");
        if (g_uvc_tx_rc < 0) { rsp_ch(&p, '-'); rsp_u32(&p, (uint32_t)(-g_uvc_tx_rc)); }
        else rsp_u32(&p, (uint32_t)g_uvc_tx_rc);
        rsp_str(&p, ",\"tx_len\":"); rsp_u32(&p, g_uvc_tx_len);
        rsp_str(&p, ",\"u148\":"); rsp_u32(&p, MEM32(0x21000148u));
        rsp_str(&p, ",\"uspd\":"); rsp_u32(&p, *(volatile uint8_t *)0xC14CB186u);
#ifdef EXT32PLUS
        {
            uint32_t paddr = PAGE_NOW;
            rsp_str(&p, ",\"ota_chunk\":1024");
            rsp_str(&p, ",\"pid\":"); rsp_u32(&p, paddr ? MEM32(paddr) : 0u);
            rsp_str(&p, ",\"tab\":"); rsp_u32(&p, MEM32(0x416D6B24u) & 7u);
            rsp_str(&p, ",\"sub\":"); rsp_u32(&p, MEM32(0x416D5B40u));
            rsp_str(&p, ",\"plane\":"); rsp_u32(&p, MEM32(0x416D6ACCu));
        rsp_str(&p, ",\"tmask\":"); rsp_u32(&p, MEM32(0xC14E1250u));
        rsp_str(&p, ",\"u414\":"); rsp_u32(&p, *(volatile uint8_t *)0xC1514A14u);
        }
#endif
        rsp_str(&p, "}\n");
        send_text(handle, http_resp, (uint32_t)p, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/mta") == 0) {
        dev_log_line("HTTP", "/mta", 1);
        mta_start_scan();
        send_text(handle, "OK SCAN\n", 8, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/uvc") == 0) {
        const char *v = query_param(uri + 5, "enc");
        if (v && *v == '1') {
            dev_log_line("UVC", "force_enc", 1);
            FW_UVC_START_ENC(2u, 1u);
            *(volatile uint8_t *)0xC159C8E0u = 3u;
            send_text(handle, "OK ENC\n", 7, 1);
            return 1;
        }
        dev_log_line("HTTP", "/uvc", 1);
        dev_usb_mode = 1u;
        dev_apply_usb_mode();
        g_uvc_want = 1u;
        send_text(handle, "OK UVC8\n", 8, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/usb") == 0) {
        const char *q = uri + 5;
        const char *v = query_param(q, "mode");
        if (v) dev_usb_mode = parse_u32(v) % 4u;
        else dev_usb_mode = (dev_usb_mode + 1u) % 4u;
        dev_apply_usb_mode();
        const char *vo = query_param(q, "open");
        if (vo && *vo == '1') {
            g_uvc_want = 3u;
        }
        dev_log_begin("HTTP");
        dev_log_str("/usb mode="); dev_log_u32(dev_usb_mode);
        dev_log_end(1);
        size_t p = 0; http_resp[0] = 0;
        rsp_str(&p, "OK USB="); rsp_u32(&p, dev_usb_mode); rsp_str(&p, "\n");
        send_text(handle, http_resp, (uint32_t)p, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/hdmi") == 0) {
        const char *q = uri + 6;
        const char *v = query_param(q, "on");
        if (v) dev_hdmi_live = parse_u32(v) ? 1u : 0u;
        else dev_hdmi_live = dev_hdmi_live ? 0u : 1u;
        dev_log_begin("HTTP");
        dev_log_str("/hdmi on="); dev_log_u32(dev_hdmi_live);
        dev_log_end(1);
        size_t p = 0; http_resp[0] = 0;
        rsp_str(&p, "OK HDMI="); rsp_u32(&p, dev_hdmi_live); rsp_str(&p, "\n");
        send_text(handle, http_resp, (uint32_t)p, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/up") == 0) {
        /* Firmware replaces '?' with '\0', so query starts at uri + 4 */
        const char *q = uri + 4;
        const char *v;
#ifdef EXT32PLUS
        if ((v = query_param(q, "reset")) != NULL && *v == '1') {
            ota_active = 1u;
            ota_close_fh();
            ota_len = 0u;
            ota_file_pos = 0u;
            ota_buf_used = 0u;
            ota_rx_sum = 0u;
            ota_st = 0u;
            ota_next_log_kb = 65536u;
            dev_log_line("OTA", "reset", 0);
            send_text(handle, "OK RESET\n", 9, 1);
            return 1;
        }
        if ((v = query_param(q, "commit")) != NULL) {
            uint32_t len = parse_u32(v);
            if (len != ota_len || !validate_m1plus_tmp(len)) {
                ota_st = 3u;
                ota_active = 0u;
                size_t p = 0; http_resp[0] = 0;
                rsp_str(&p, "ERR_CSUM s="); rsp_u32(&p, ota_fail_stg);
                rsp_str(&p, " f="); rsp_u32(&p, ota_fail_fsz);
                rsp_str(&p, " r="); rsp_u32(&p, ota_rx_sum);
                rsp_str(&p, " d="); rsp_u32(&p, ota_fail_sd);
                rsp_ch(&p, '\n');
                dev_log_begin("OTA");
                dev_log_str("commit fail len="); dev_log_u32(len);
                dev_log_str(" rx="); dev_log_u32(ota_len);
                dev_log_str(" s="); dev_log_u32(ota_fail_stg);
                dev_log_str(" f="); dev_log_u32(ota_fail_fsz);
                dev_log_str(" r="); dev_log_hex(ota_rx_sum);
                dev_log_str(" d="); dev_log_hex(ota_fail_sd);
                dev_log_end(1);
                send_text(handle, http_resp, (uint32_t)p, 1);
                return 1;
            }
            dev_log_begin("OTA");
            dev_log_str("commit ok len="); dev_log_u32(len);
            dev_log_end(1);
            ota_commit_len = len;
            ota_st = 1u;
            u32 a = 0u;
            file_job(ota_commit_tmp_worker, &a, 4);
            send_text(handle, "OK COMMIT\n", 10, 1);
            return 1;
        }
        const char *vo = query_param(q, "o");
        const char *vd = query_param(q, "d");
        if (vo && vd) {
            uint32_t off = parse_u32(vo);
            size_t bl = 0;
            while (vd[bl] && vd[bl] != '&' && bl < 1408u) bl++;
            if (off == ota_len && off < OTA_MAX_F3) {
                if (ota_buf_used + 1024u > OTA_CHUNK_SZ) {
                    if (ota_flush_tmp() != 0) {
                        ota_st = 3u;
                        ota_active = 0u;
                        dev_log_line("OTA", "err_wr", 1);
                        send_text(handle, "ERR_WR\n", 7, 1);
                        return 1;
                    }
                }
                uint8_t *dst = (uint8_t *)(OTA_STREAM_BUF + ota_buf_used);
                int dec = mta_b64_decode(vd, bl, dst, OTA_CHUNK_SZ - ota_buf_used);
                if (dec >= 0) {
                    uint32_t dlen = (uint32_t)dec;
                    if ((dlen & 3u) == 0u && (ota_len & 3u) == 0u) {
                        for (uint32_t i = 0u; i < dlen; i += 4u) {
                            ota_rx_sum += (uint32_t)dst[i] |
                                          ((uint32_t)dst[i + 1u] << 8) |
                                          ((uint32_t)dst[i + 2u] << 16) |
                                          ((uint32_t)dst[i + 3u] << 24);
                        }
                    }
                    ota_buf_used += dlen;
                    ota_len += dlen;
                    if (ota_next_log_kb && ota_len >= ota_next_log_kb) {
                        dev_log_begin("OTA");
                        dev_log_str("rx="); dev_log_u32(ota_len);
                        dev_log_end(0);
                        ota_next_log_kb += 65536u;
                    }
                    send_text(handle, "OK\n", 3, 1);
                    return 1;
                }
            }
            dev_log_begin("OTA");
            dev_log_str("err_chunk off="); dev_log_u32(off);
            dev_log_str(" exp="); dev_log_u32(ota_len);
            dev_log_end(1);
            send_text(handle, "ERR_CHUNK\n", 10, 1);
            return 1;
        }
        send_text(handle, "ERR_ARG\n", 8, 1);
        return 1;
#else
        if ((v = query_param(q, "reset")) != NULL && *v == '1') {
            ota_len = 0;
            ota_st = 0;
            ota_next_log_kb = 65536u;
            dev_log_line("OTA", "reset", 0);
            send_text(handle, "OK RESET\n", 9, 1);
            return 1;
        }
        if ((v = query_param(q, "commit")) != NULL) {
            uint32_t len = parse_u32(v);
            if (!validate_m1plus(len)) {
                ota_st = 3;
                dev_log_begin("OTA");
                dev_log_str("commit fail len="); dev_log_u32(len);
                dev_log_end(1);
                send_text(handle, "ERR_CSUM\n", 9, 1);
                return 1;
            }
            dev_log_begin("OTA");
            dev_log_str("commit ok len="); dev_log_u32(len);
            dev_log_end(1);
            ota_commit_len = len;
            ota_st = 1;
            u32 a = 0;
            file_job(ota_save_worker, &a, 4);
            send_text(handle, "OK COMMIT\n", 10, 1);
            return 1;
        }
        const char *vo = query_param(q, "o");
        const char *vd = query_param(q, "d");
        if (vo && vd) {
            uint32_t off = parse_u32(vo);
            char b64[1024];
            size_t bl = 0;
            while (vd[bl] && vd[bl] != '&' && bl + 1 < sizeof(b64)) {
                char c = vd[bl];
                if (c == '-') c = '+';
                else if (c == '_') c = '/';
                b64[bl++] = c;
            }
            b64[bl] = 0;
            if (off < OTA_MAX) {
                int dec = mta_b64_decode(b64, bl, (uint8_t *)(OTA_BUF + off), OTA_MAX - off);
                if (dec >= 0) {
                    if (off + (uint32_t)dec > ota_len)
                        ota_len = off + (uint32_t)dec;
                    if (ota_next_log_kb && ota_len >= ota_next_log_kb) {
                        dev_log_begin("OTA");
                        dev_log_str("rx="); dev_log_u32(ota_len);
                        dev_log_end(0);
                        ota_next_log_kb += 65536u;
                    }
                    send_text(handle, "OK\n", 3, 1);
                    return 1;
                }
            }
            dev_log_begin("OTA");
            dev_log_str("err_chunk off="); dev_log_u32(off);
            dev_log_end(1);
            send_text(handle, "ERR_CHUNK\n", 10, 1);
            return 1;
        }
        send_text(handle, "ERR_ARG\n", 8, 1);
        return 1;
#endif
    }
    return 0;
}
