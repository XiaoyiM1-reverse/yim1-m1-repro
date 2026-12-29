/* Chained extension module for author's Yi M1 3.2+ (firmware 3.2-f3, M1PLUS 149).
 *
 * Relocated BEFORE author's untouched "ADRP" AirDrop overlay:
 *   EXT_BASE = 0x01632600 (entry = 0xC1632604, preceded by "3-f3" magic)
 *   ADRP     = 0x01648000 (file offset hdr[7] = 0x6E000, size 0x559E4, sum==0)
 *
 * Live View stays 100% untouched author 3.2+ UI.
 * USB / HDMI / Android MTA (互传联盟) is integrated as a dedicated full-width
 * native Row 4 (y=340..409, 70px) inside "设置 -> 基础设置" (page 0x0B00, sub=0x32),
 * rendered with smooth 2bpp anti-aliased Chinese + ASCII glyphs (微软雅黑)
 * using author's exact 3-level CLUT ramps.
 */
#include <stdint.h>
#include "../module/mod.h"
#include "mta_dev.h"
#include "mta_ui.h"
#include "mta_wifi.h"
#include "ext_zh_font.h"

#define EXT_BASE        0x01632600u
#ifdef BSS
#define EXT_BSS         BSS
#else
#define EXT_BSS         0x4169DC00u
#endif
#ifdef BSS_SIZE
#define EXT_BSS_SIZE    BSS_SIZE
#else
#define EXT_BSS_SIZE    0x2400u
#endif

#define PAGE_SETTINGS       0x0B00u   /* 全部设置 (6-tab Settings screen on Plane 3) */
#define PAGE_PLAYBACK       0x4004u   /* Playback screen (author AirDrop swipe-up entry) */
#define SUB_BASIC_SETTINGS  0x32u     /* 设置 -> 基础设置 (Rows 0..3 used, Row 4..5 free!) */
#define SUB_CONN_SETTINGS   0x48u     /* 设置 -> 视频/连接 -> 连接设置 */
#define GLOBAL_MSG_PTR      0xC09BBFD0u
#define AUTHOR_OSD_PLANE    MEM32(0x416D6ACCu)
#define AUTHOR_OSD_FB       MEM32(0x416D6AD0u)
#define AUTHOR_MENU_SUB     MEM32(0x416D5B40u)
#define AUTHOR_MENU_TAB     (MEM32(0x416D6B24u) & 7u)

typedef void (*fn_osd_flush_t)(u32 zero, u32 mask);
typedef void (*fn_osd_show_t)(u32 plane, u32 mode);
typedef u32  (*fn_plane_word_t)(u32 plane);
typedef void (*fn_void_t)(void);
typedef u32  (*fn_u32_void_t)(void);
typedef u32  (*fn_global_msg_t)(u32 ctx, const u32 *msg);
typedef void (*fn_pb_name_t)(char *out, int idx);
typedef void (*fn_airdrop_t)(u32 arg);

#define FW_OSD_FLUSH(z, m)      ((fn_osd_flush_t)0x0004B5B8u)((z), (m))
#define AUTHOR_PB_OSD_PREP()    ((fn_void_t)0x015E75ACu)()
#define FW_OSD_PLANE_SHOW(p, m) ((fn_osd_show_t)0x0014D730u)((p), (m))
#define FW_PLANE_WORD(p)        ((fn_plane_word_t)0x00051E28u)((p))
#define AUTHOR_DRAW_0B00_FULL() ((fn_void_t)0x015ED2D1u)()
#define AUTHOR_NEW_UI_ON()      (((fn_u32_void_t)0x015F8798u)())
#define FW_PLAYBACK_NAME        ((fn_pb_name_t)0x0015FB60u)
#define AUTHOR_AIRDROP_OPEN     ((fn_airdrop_t)0x015F7875u)
#define AUTHOR_4004_ENTER       ((fn_void_t)0x015F781Du)
#define AUTHOR_4004_DRAW        ((fn_airdrop_t)0x015F7875u)
#define AUTHOR_4004_MSG         ((void (*)(u32, const u32 *))0x015F78F9u)
#define AUTHOR_4004_EXIT        ((fn_void_t)0x015F7989u)
#define AUTHOR_PAGE_SWITCH      ((void (*)(u32, u32))0x0160B500u)
#define AUTHOR_TOUCH_UP_ACK     ((fn_void_t)0x0160B510u)
#define C_TRANS                 0x18u

#define BL_OP           0xEB000000u
#define B_OP            0xEA000000u
#define OLD_WIFI_STOP   0xE92D4003u   /* push {r0, r1, lr} at 0x001639EC */
#define OLD_USB         0xEB0924F3u
#define OLD_USB_SEL     0xE5D3000Cu   /* ldrb r0, [r3, #0xc] at 0x000B1958 */
#define OLD_USB_PLUG    0xE92D4010u   /* push {r4, lr} at 0x000B1C40 */
#define OLD_USB_UNPLUG  0xE92D4010u   /* push {r4, lr} at 0x000B1CC8 */
#define OLD_USB_UI      0xE92D4013u   /* push {r0, r1, r4, lr} at 0x00150AAC */
#define OLD_1D00_OPEN   0xE92D4070u   /* push {r4, r5, r6, lr} at 0x001862D4 */
#define OLD_PGSW        0xE92D40F0u   /* push {r4, r5, r6, r7, lr} at 0x0014930C */
#define OLD_1D00_WSESS  0xEBFF71C7u   /* bl #0x162624 at 0x00185F00 */
#define OLD_WIFI_USB_CMP   0xE3510001u /* cmp r1, #1 at 0x000AAEF8 */
#define NEW_WIFI_USB_CMP   0xE3510063u /* cmp r1, #99 (allow Wi-Fi toggle while USB active) */
#define OLD_VBUS_REBOOT    0x1A00000Du /* bne #0x2add4 at 0x0002AD98 */
#define NEW_VBUS_REBOOT    0xEA00000Du /* b #0x2add4 (block VBUS-loss reboot when 0xC14C76D7==1) */
#define OLD_USBTASK_REBOOT 0xEB01C445u /* bl #0x125d1c at 0x000B4C00 */
#define NEW_USBTASK_REBOOT 0xEA00000Cu /* b #0xb4c38 (skip 0x14000002 + dd744(6) + aaec4(1) reboot) */
#define OLD_TOUCH_USB      0x01D100D0u /* ldrsbeq r0, [r1] (0xC14C76D7) at 0x000267B0 & 0x000267DC */
#define NEW_TOUCH_USB      0x03A00000u /* moveq r0, #0 (keep touch enabled while USB active) */
#define OLD_LV_1D02_A      0x0A000015u /* beq #0x129194 at 0x00129138 */
#define NEW_LV_1D02_A      0xEA000015u /* b #0x129194 (never draw Live View 0x1D02 USB banner) */
#define OLD_LV_1D02_B      0xE3540000u /* cmp r4, #0 at 0x00128E38 */
#define NEW_LV_1D02_B      0xEA000005u /* b #0x128e54 (skip Live View 0x1D02 write) */
#define OLD_UVC_EP0_GET 0xEBFFFFB1u   /* bl #0x30b824 at 0x0030B958 */
#define OLD_UVC_EP0_SET 0xEBFFFFA5u   /* bl #0x30b824 at 0x0030B988 */
#define OLD_USB_SETUP   0xEB0002A3u   /* bl #0x2ecd00 at 0x002EC26C */
#define OLD_UVC_TX      0xEB0BD008u   /* bl #0x309dfc at 0x00015DD4 */
#define OLD_EP0_OUT_ACK 0x05810000u   /* streq r0, [r1] at 0x002ED74C (premature 0x21000120|=1) */
#define OLD_UVC_FRM_W   0xF0014000u   /* VS_FRAME_MJPEG 320x240 at 0x0085D94C */
#define OLD_UVC_CFG_BL  0xEB003350u   /* bl #0x30bbf0 at 0x002FEEA8 */
#define OLD_UVC_PID     0x0000012Eu   /* USB PID literal at 0x000B4DB0 (modes > 4) */
#define NEW_UVC_PID     0x0000012Fu   /* Fresh PID so Windows displays YI-M1 immediately */
#define OLD_UVC_TBL0    0x00030002u   /* UVC format/frame table at 0x0054B188 */
#define OLD_EP_WAIT_MSK 0xE38010D0u   /* orr r1, r0, #0xd0 at 0x002ED2C0 (includes EP0 SETUP 0x80!) */
#define NEW_EP_WAIT_MSK 0xE3801050u   /* orr r1, r0, #0x50 (drop 0x80; keep 0x40 abort + 0x10 disconn) */
#define ARM_NOP         0xE1A00000u
#define OLD_WEB         0xE5940008u
#define OLD_PMSG        0xE92D44F0u

#define SCREEN_W        720
#define SCREEN_H        480
#define OSD_PLANE_MENU  3u

/* Exact author 0x0B00 sub-menu geometry (verified from 0x015EA1C6..0x015EA29A) */
#define PANE_X          176
#define ENTRY_PANE_W    520                 /* x=176..695 (matches author's 基础设置 rows 0..3) */
#define ENTRY_RIGHT     (PANE_X + ENTRY_PANE_W)
#define OPEN_PANE_W     (SCREEN_W - PANE_X) /* 544: x=176..719 covers far-right edge cleanly */
#define OPEN_RIGHT      SCREEN_W
#define HDR_H           60
#define ROW_H           70
#define TEXT_X          204                 /* 0xCC */
#define ENTRY_DIV_W     492                 /* 204 + 492 = 696 */
#define OPEN_DIV_W      (SCREEN_W - TEXT_X) /* 516: 204 + 516 = 720 */

/* Dedicated full-width Row 4 inside "设置 -> 基础设置" (y=340..409, below author's 4 rows 60..339) */
#define BTN_X           PANE_X
#define BTN_Y           (HDR_H + 4 * ROW_H) /* 340 */
#define BTN_W           ENTRY_PANE_W        /* 520 */
#define BTN_H           ROW_H               /* 70 */

/* Author's exact 0x0B00 8-bit CLUT palette indices on OSD Plane 3 */
#define C_BG_RIGHT      0x16u   /* Dark charcoal right list background */
#define C_HDR_BG        0x35u   /* Sub-menu header bar background (0x015EA094) */
#define C_DIV_SUB       0x30u   /* Sub-menu 2px row divider (0x015EA286) */
#define C_LINE          0x97u   /* Vertical left border (0x015ED324) */

/* Author's exact 3-level CLUT anti-aliasing ramps (0x0160D4D2..0x0160ECF4) */
static const u8 k_ramp_white[3] = {0xB9u, 0xD0u, 0xDBu};
static const u8 k_ramp_amber[3] = {0xE1u, 0xE2u, 0xE3u};
static const u8 k_ramp_grey[3]  = {0x35u, 0xA1u, 0xBBu};

extern s32 whole_file(char *path, const void *data, u32 n);
extern void author_tick_v(void);
extern void ext_begin(void);
extern void ext_tick_v(void);
extern void ext_web_v(void);
extern void ext_pmsg_v(void);

/* All globals zero-initialized in .bss (no writable .data!) */
u32 g_orig_web;
u32 g_orig_pmsg;
static u32 g_orig_global_msg;
static u32 g_in_settings;
static u32 g_last_tab;
static u32 g_last_sub;
static u32 g_set_draw_countdown;
static u32 g_need_full_restore;
static u32 g_last_redraw_ms;
static u32 g_panel_open;
static u32 g_down_in_ext;
static s32 g_down_x;
static s32 g_down_y;
static u32 g_drawn_mta_st;
static u32 g_drawn_devs;
static int g_drawn_wst;
static u32 g_last_ms;
static u32 g_cpu2_rc;
static u32 g_logged_tick;
static char g_blog[1024];
static u32 g_blen;

/* Playback (0x4004) swipe-up 2-way chooser state (all zero-initialized in .bss) */
static u32 g_pb_mode;      /* 0 none, 1 chooser, 2 MTA picker, 3 author AirDrop */
static u32 g_pb_mode_t0;
static u32 g_pb_last_pid;
static u32 g_pb_last_dev;
static u32 g_drawn_pct;
static u32 g_pb_airdrop_arg;
static u32 g_pb_down;
static s32 g_pb_down_x;
static s32 g_pb_down_y;
static volatile u8 *g_draw_fb;
static char g_pb_photo_path[64];
static char g_pb_photo_name[20];
void ext_4004_draw(u32 arg);

static void request_pb_redraw(void) {
    u32 q[3];
    q[0] = (u32)ext_4004_draw;
    q[1] = 0xFu;
    q[2] = 0u;
    osd_request(q);
}

__asm__(
    ".section .text.entry, \"ax\"\n"
    ".word 0x33662D33\n"                  /* "3-f3" tag required at entry-4 by 3.2-f3 loader */
    ".global ext_entry\n"
    "ext_entry:\n"
    "  push {r4, lr}\n"
    "  ldr r0, =0x01632600\n"
    "  ldr r1, =ext_end - 1\n"
    "  ldr r3, =dcache_drop\n"
    "  mov lr, pc\n"
    "  bx r3\n"
    "  ldr r3, =0xC15DA024\n"             /* Run author's 3.2+ entry first */
    "  mov lr, pc\n"
    "  bx r3\n"
    "  pop {r4, lr}\n"
    "  ldr r0, =ext_begin\n"
    "  bx r0\n"
    ".ltorg\n"
    ".text\n"
);

/* ----------------------------------------------------------- Boot log */
static void blog_ch(char c) {
    if (g_blen + 1u < sizeof(g_blog)) {
        g_blog[g_blen++] = c;
        g_blog[g_blen] = 0;
    }
}
static void blog_str(const char *s) { while (*s) blog_ch(*s++); }
static void blog_nl(void) { blog_ch('\r'); blog_ch('\n'); }
static void blog_hex(u32 v) {
    static const char HX[] = "0123456789ABCDEF";
    for (int i = 7; i >= 0; i--) blog_ch(HX[(v >> (i * 4)) & 0xFu]);
}
static void blog_flush(void) {
    if (g_blen > 0u) whole_file("\\EXTBOOT.LOG", g_blog, g_blen);
}

static u32 decode_branch_target(u32 at, u32 insn) {
    u32 op = insn >> 24;
    if (op != 0xEAu && op != 0xEBu) return 0u;
    int32_t imm = (int32_t)(insn << 8) >> 8;
    return (u32)((int32_t)(at + 8u) + (imm << 2));
}

static u32 encode_branch(u32 op, u32 at, u32 to) {
    return op | (((to - at - 8u) >> 2) & 0xFFFFFFu);
}

/* Relocated Live Photo PCM DMA buffer helper for author's 3.2+ snd.c prepare():
 *   Original 3.2+ placed DMA at 0x01612200 & MONO at 0x01641200 (colliding with
 *   our extension/ADRP/BSS/MTA_RAM). We carve 640 KB from the top of RING
 *   (0x1D203C00..0x1D54E400 -> RINGSZ 0x2A8000 ending at 0x1D4ABC00) and place:
 *     DMA  = 0x1D4B0000 (192,000 B = 0x2EE00, ends 0x1D4DEE00; 17 KB guard)
 *     MONO = 0x1D4DF000 (453,632 B = 0x6EC00, ends 0x1D54DC00;  2 KB guard) */
void ext_snd_pcm_buf(u32 start_q, u32 end_q, u32 step_q) {
    (void)start_q;
    (void)end_q;
    ((void (*)(u32, u32, u32))0x00400CE0u)(
        0x1D4B0000u >> 2,
        (0x1D4B0000u + 192000u) >> 2,
        step_q
    );
}

static int in_0b00_new_ui(void) {
    u32 paddr = PAGE_NOW;
    /* Do NOT gate on AUTHOR_OSD_PLANE == 3u: author overwrites it ~400 ms after entry! */
    return (paddr && MEM32(paddr) == PAGE_SETTINGS && AUTHOR_NEW_UI_ON() != 0u);
}

/* ----------------------------------------------------------- 8-bit OSD Plane 3 drawing */
static volatile u8 *menu_fb(void) {
    u32 pw = plane_word(OSD_PLANE_MENU);
    if (!pw) return 0;
    return (volatile u8 *)(VIEW + 4u * pw);
}

static volatile u8 *pb_fb(void) {
    u32 pw = FW_PLANE_WORD(1u);
    if (!pw) return 0;
    return (volatile u8 *)(VIEW + 4u * pw);
}

static void ext_fill_rect(int x, int y, int w, int h, u8 col) {
    volatile u8 *fb = g_draw_fb ? g_draw_fb : menu_fb();
    if (!fb) return;
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > SCREEN_W) w = SCREEN_W - x;
    if (y + h > SCREEN_H) h = SCREEN_H - y;
    for (int j = 0; j < h; j++) {
        volatile u8 *row = fb + (y + j) * SCREEN_W + x;
        for (int i = 0; i < w; i++) row[i] = col;
    }
}

static u32 next_utf8_cp(const char **pp) {
    const u8 *s = (const u8 *)(*pp);
    u8 c = s[0];
    if (!c) return 0u;
    if (c < 0x80u) {
        *pp += 1;
        if (c >= 'a' && c <= 'z') c = (u8)(c - 'a' + 'A');
        return (u32)c;
    }
    if ((c & 0xE0u) == 0xC0u && (s[1] & 0xC0u) == 0x80u) {
        *pp += 2;
        return ((u32)(c & 0x1Fu) << 6) | (u32)(s[1] & 0x3Fu);
    }
    if ((c & 0xF0u) == 0xE0u && (s[1] & 0xC0u) == 0x80u && (s[2] & 0xC0u) == 0x80u) {
        *pp += 3;
        return ((u32)(c & 0x0Fu) << 12) | ((u32)(s[1] & 0x3Fu) << 6) | (u32)(s[2] & 0x3Fu);
    }
    *pp += 1;
    return (u32)'?';
}

static const struct zh_glyph *find_glyph(u32 cp) {
    int lo = 0, hi = (int)ZH_GLYPH_COUNT - 1;
    while (lo <= hi) {
        int mid = (lo + hi) >> 1;
        u32 mcp = k_zh_glyphs[mid].cp;
        if (mcp == cp) return &k_zh_glyphs[mid];
        if (mcp < cp) lo = mid + 1;
        else hi = mid - 1;
    }
    return 0;
}

static int ext_measure_utf8(const char *s) {
    int w = 0;
    const char *p = s;
    u32 cp;
    while (p && (cp = next_utf8_cp(&p)) != 0u) {
        const struct zh_glyph *g = find_glyph(cp);
        if (!g) g = find_glyph((u32)'?');
        w += g ? (int)g->adv : 8;
    }
    return w;
}

static void ext_draw_utf8(int x, int y_top, const char *s, const u8 ramp[3], int max_x) {
    volatile u8 *fb = g_draw_fb ? g_draw_fb : menu_fb();
    if (!fb || !s) return;
    const char *p = s;
    int cx = x;
    u32 cp;
    while ((cp = next_utf8_cp(&p)) != 0u) {
        const struct zh_glyph *g = find_glyph(cp);
        if (!g) g = find_glyph((u32)'?');
        if (!g) continue;
        if (cx + (int)g->adv > max_x) break;
        if (g->w && g->h) {
            const u8 *bp = &k_zh_bits[g->off];
            u32 bit_i = 0u;
            for (int r = 0; r < (int)g->h; r++) {
                int py = y_top + (int)g->yoff + r;
                if (py >= 0 && py < SCREEN_H) {
                    volatile u8 *dst = fb + py * SCREEN_W + cx;
                    for (int c = 0; c < (int)g->w; c++) {
                        u8 v = (u8)((bp[bit_i >> 2] >> ((bit_i & 3u) << 1)) & 3u);
                        if (v && cx + c >= 0 && cx + c < max_x)
                            dst[c] = ramp[v - 1u];
                        bit_i++;
                    }
                } else {
                    bit_i += (u32)g->w;
                }
            }
        }
        cx += (int)g->adv;
    }
}

static void draw_row(int row, const char *left, const char *right, const u8 rramp[3]) {
    int y = HDR_H + row * ROW_H;
    int ty = y + (ROW_H - ZH_LINE_H) / 2;
    ext_draw_utf8(TEXT_X, ty, left, k_ramp_white, OPEN_RIGHT - 24);
    if (right && right[0]) {
        int rw = ext_measure_utf8(right);
        int rx = OPEN_RIGHT - 24 - rw;
        if (rx < PANE_X + 200) rx = PANE_X + 200;
        ext_draw_utf8(rx, ty, right, rramp, OPEN_RIGHT - 16);
    }
    ext_fill_rect(TEXT_X, y + ROW_H - 2, OPEN_DIV_W, 2, C_DIV_SUB);
}

static void draw_settings_entry(void) {
    /* Dedicated full-width Row 4 (y=340..409, 70px) inside "设置 -> 基础设置" (sub=0x32) */
    int ty = BTN_Y + (BTN_H - ZH_LINE_H) / 2;
    ext_fill_rect(BTN_X, BTN_Y, BTN_W, BTN_H, C_BG_RIGHT);
    ext_fill_rect(BTN_X, BTN_Y, 2, BTN_H, C_LINE);
    ext_draw_utf8(TEXT_X, ty, "扩展功能 (USB/HDMI/互传)", k_ramp_white, ENTRY_RIGHT - 34);
    ext_draw_utf8(ENTRY_RIGHT - 26, ty, ">", k_ramp_amber, ENTRY_RIGHT - 8);
    ext_fill_rect(TEXT_X, BTN_Y + BTN_H - 2, ENTRY_DIV_W, 2, C_DIV_SUB);
}

static void draw_conn_wifi_row(void) {
    int wst = m1_wifi_state();
    g_drawn_wst = wst;
    int y = 410;
    int ty = y + (ROW_H - ZH_LINE_H) / 2;
    const char *lbl = (wst == 2) ? "WI-FI 开启" :
                      (wst == 1) ? "WI-FI 连接中" : "WI-FI 关闭";
    ext_fill_rect(PANE_X, y, ENTRY_PANE_W, ROW_H, C_BG_RIGHT);
    ext_fill_rect(PANE_X, y, 2, ROW_H, C_LINE);
    ext_fill_rect(TEXT_X, y, ENTRY_DIV_W, 2, C_DIV_SUB);
    ext_draw_utf8(TEXT_X, ty, lbl, (wst > 0) ? k_ramp_amber : k_ramp_grey, ENTRY_RIGHT - 90);
    if (wst > 0) {
        int rw = ext_measure_utf8("关闭 >");
        ext_draw_utf8(ENTRY_RIGHT - 20 - rw, ty, "关闭 >", k_ramp_amber, ENTRY_RIGHT - 8);
    } else {
        int rw = ext_measure_utf8("---");
        ext_draw_utf8(ENTRY_RIGHT - 20 - rw, ty, "---", k_ramp_grey, ENTRY_RIGHT - 8);
    }
}

static void draw_settings_pane(void) {
    int wst = m1_wifi_state();
    g_drawn_mta_st = mta_st.state;
    g_drawn_devs = mta_st.dev_count;
    g_drawn_wst = wst;

    /* Full-width right pane x=176..719: seamless header (60px) + 6 rows (70px) = 480px */
    ext_fill_rect(PANE_X, 0, OPEN_PANE_W, SCREEN_H, C_BG_RIGHT);
    ext_fill_rect(PANE_X, 0, OPEN_PANE_W, HDR_H, C_HDR_BG);
    ext_fill_rect(PANE_X, 0, 2, SCREEN_H, C_LINE);
    ext_draw_utf8(TEXT_X, (HDR_H - ZH_LINE_H) / 2, "<  扩展功能", k_ramp_white, OPEN_RIGHT - 24);

    /* Row 0: USB MODE */
    const char *u_val = (dev_usb_mode == 1u) ? "电脑摄像头" :
                        (dev_usb_mode == 2u) ? "PTP 调试" :
                        (dev_usb_mode == 3u) ? "USB 调试" : "U盘存储";
    draw_row(0, "USB 模式", u_val, k_ramp_amber);

    /* Row 1: HDMI LIVE */
    draw_row(1, "HDMI 实时画面", dev_hdmi_live ? "开启" : "关闭", k_ramp_amber);

    /* Row 2: ANDROID MTA SCAN / STOP */
    const char *m_val = "扫描设备 >";
    if (mta_st.state == 1) m_val = "扫描中 [停止]";
    else if (mta_st.state == 2 || mta_st.state == 3) m_val = "连接中 [停止]";
    else if (mta_st.state == 4) m_val = "发送中 [停止]";
    else if (mta_st.state == 5 && mta_st.dev_count == 0) m_val = "未发现 [重扫]";
    else if (mta_st.state == 5) m_val = "重新扫描 >";
    else if (mta_st.state == 6) m_val = "重试 >";
    draw_row(2, "安卓互传", m_val, k_ramp_amber);

    /* Row 3 & 4: Top 2 discovered Android phone cards */
    for (u32 i = 0; i < 2; i++) {
        char lbl[40];
        int ok = mta_get_dev_label(i, lbl, (int)sizeof(lbl));
        if (ok) {
            draw_row((int)(3 + i), lbl, "发送 >", k_ramp_amber);
        } else {
            draw_row((int)(3 + i), i == 0 ? "附近手机 #1" : "附近手机 #2", "---", k_ramp_grey);
        }
    }

    /* Row 5: BACK + live Wi-Fi status / 1-tap OFF */
    const char *w_val = (wst == 2) ? "WI-FI 开启 [关闭]" :
                        (wst == 1) ? "WI-FI 连接中 [关闭]" : "WI-FI 关闭";
    draw_row(5, "< 返回", w_val, (wst > 0) ? k_ramp_amber : k_ramp_grey);
}

static void ext_osd_draw_cb(u32 arg) {
    (void)arg;
    if (!in_0b00_new_ui()) {
        g_need_full_restore = 0u;
        return;
    }
    if (g_need_full_restore) {
        g_need_full_restore = 0u;
        volatile u8 *fb = menu_fb();
        if (fb) {
            AUTHOR_OSD_PLANE = OSD_PLANE_MENU;
            AUTHOR_OSD_FB = (u32)fb;
        }
        AUTHOR_DRAW_0B00_FULL();
        if (AUTHOR_MENU_SUB == SUB_BASIC_SETTINGS)
            draw_settings_entry();
        else if (AUTHOR_MENU_SUB == SUB_CONN_SETTINGS)
            draw_conn_wifi_row();
        FW_OSD_FLUSH(0u, 4u);
        return;
    }
    if (g_panel_open) {
        draw_settings_pane();
        FW_OSD_FLUSH(0u, 4u);
    } else if (AUTHOR_MENU_SUB == SUB_BASIC_SETTINGS) {
        draw_settings_entry();
        FW_OSD_FLUSH(0u, 4u);
    } else if (AUTHOR_MENU_SUB == SUB_CONN_SETTINGS) {
        draw_conn_wifi_row();
        FW_OSD_FLUSH(0u, 4u);
    }
}

static void request_redraw(void) {
    g_last_redraw_ms = now_ms();
    u32 q[3];
    q[0] = (u32)ext_osd_draw_cb;
    q[1] = 0xFu;
    q[2] = 0u;
    osd_request(q);
}

/* ----------------------------------------------------------- Settings (0x0B00) global msg hook */
static int ext_read_touch_xy(const u32 *msg, int *ox, int *oy) {
    if (!msg || !msg[3]) return 0;
    const u32 *outer = (const u32 *)msg[3];
    if (!outer[1]) return 0;
    const u32 *inner = (const u32 *)outer[1];
    u32 xy = inner[1];
    *ox = (int)(s16)(xy & 0xFFFFu);
    *oy = (int)((s32)xy >> 16);
    return 1;
}

static int in_btn(int x, int y) {
    return (x >= BTN_X && x < BTN_X + BTN_W && y >= BTN_Y && y < BTN_Y + BTN_H);
}

static void close_pane_and_restore(void) {
    g_panel_open = 0u;
    g_need_full_restore = 1u;
    request_redraw();
}

static void handle_settings_click(int x, int y) {
    if (!g_panel_open) {
        if (in_btn(x, y)) {
            g_panel_open = 1u;
            dev_log_line("UI", "OPEN_PANE", 1);
            request_redraw();
        }
        return;
    }

    if (x < PANE_X || x >= OPEN_RIGHT || y < 0 || y >= SCREEN_H) return;
    if (y < HDR_H + 6) {
        dev_log_line("UI", "CLOSE_PANE_HDR", 0);
        close_pane_and_restore();
        return;
    }
    int row = (y - HDR_H) / ROW_H;
    if (row == 0) {
        dev_usb_mode = (dev_usb_mode + 1u) % 4u;
        dev_apply_usb_mode();
        dev_log_begin("UI");
        dev_log_str("USB -> "); dev_log_u32(dev_usb_mode);
        dev_log_end(1);
        request_redraw();
    } else if (row == 1) {
        dev_hdmi_live = dev_hdmi_live ? 0u : 1u;
        dev_log_begin("UI");
        dev_log_str("HDMI -> "); dev_log_u32(dev_hdmi_live);
        dev_log_end(1);
        request_redraw();
    } else if (row == 2) {
        if (mta_st.state >= 1 && mta_st.state <= 4) {
            dev_log_line("UI", "MTA_STOP", 1);
            mta_stop();
        } else {
            dev_log_line("UI", "MTA_SCAN", 1);
            dev_wifi_force_stop();
            mta_start_scan();
        }
        request_redraw();
    } else if (row == 3 || row == 4) {
        u32 idx = (u32)(row - 3);
        char tmp[8];
        if (mta_get_dev_label(idx, tmp, (int)sizeof(tmp))) {
            dev_log_begin("UI");
            dev_log_str("MTA_SEND dev="); dev_log_u32(idx);
            dev_log_end(1);
            mta_start_send_dev(0u, idx);
            request_redraw();
        }
    } else if (row == 5) {
        if (x >= 440 && m1_wifi_state() > 0) {
            dev_wifi_force_stop();
            request_redraw();
            return;
        }
        dev_log_line("UI", "CLOSE_PANE", 0);
        close_pane_and_restore();
    }
}

static void log_ui_tap(u32 id, int x, int y, u32 sub, u32 pane) {
    dev_log_begin("UI_TAP");
    dev_log_str("id="); dev_log_hex(id);
    dev_log_str(" x="); dev_log_s32(x);
    dev_log_str(" y="); dev_log_s32(y);
    dev_log_str(" sub="); dev_log_hex(sub);
    dev_log_str(" pane="); dev_log_u32(pane);
    dev_log_end(0);
}

static void read_current_playback_photo(void) {
    char fraw[8], nraw[20];
    for (int i = 0; i < 8; i++) fraw[i] = ((volatile const char *)0xC14038D4u)[i];
    for (int i = 0; i < 20; i++) nraw[i] = 0;
    FW_PLAYBACK_NAME(nraw, -1);

    int np = 0;
    for (int i = 0; i < 12 && nraw[i] && nraw[i] != ' '; i++)
        g_pb_photo_name[np++] = nraw[i];
    g_pb_photo_name[np] = 0;

    int p = 0;
    const char *pfx = "\\DCIM\\";
    while (*pfx) g_pb_photo_path[p++] = *pfx++;
    for (int i = 0; i < 8 && fraw[i] && fraw[i] != ' ' && p + 2 < (int)sizeof(g_pb_photo_path); i++)
        g_pb_photo_path[p++] = fraw[i];
    if (p + 1 < (int)sizeof(g_pb_photo_path)) g_pb_photo_path[p++] = '\\';
    for (int i = 0; i < np && p + 1 < (int)sizeof(g_pb_photo_path); i++)
        g_pb_photo_path[p++] = g_pb_photo_name[i];
    g_pb_photo_path[p] = 0;
}

static void clear_pb_overlay(void) {
    FW_OSD_FLUSH(1u, 0xFu);
    g_draw_fb = pb_fb();
    ext_fill_rect(0, 0, SCREEN_W, SCREEN_H, C_TRANS);
    g_draw_fb = 0;
    FW_OSD_FLUSH(0u, 0xFu);
}

static void draw_pb_chooser(void) {
    AUTHOR_PB_OSD_PREP();
    FW_OSD_FLUSH(1u, 0xFu);
    FW_OSD_PLANE_SHOW(2u, 0u);
    FW_OSD_PLANE_SHOW(3u, 0u);
    FW_OSD_PLANE_SHOW(4u, 0u);
    FW_OSD_PLANE_SHOW(1u, 2u);
    g_draw_fb = pb_fb();
    ext_fill_rect(0, 0, SCREEN_W, 276, C_TRANS);
    ext_fill_rect(0, 276, SCREEN_W, SCREEN_H - 276, C_BG_RIGHT);
    ext_fill_rect(0, 276, SCREEN_W, 2, C_LINE);
    ext_draw_utf8(28, 294, "发送当前照片", k_ramp_white, 260);
    if (g_pb_photo_name[0])
        ext_draw_utf8(200, 294, g_pb_photo_name, k_ramp_amber, SCREEN_W - 24);

    /* 3 button cards: 隔空投送 | 安卓互传 | 取消 */
    ext_fill_rect(30, 350, 225, 90, C_HDR_BG);
    ext_draw_utf8(92, 382, "隔空投送", k_ramp_amber, 250);
    ext_fill_rect(275, 350, 225, 90, C_HDR_BG);
    ext_draw_utf8(337, 382, "安卓互传", k_ramp_amber, 495);
    ext_fill_rect(520, 350, 170, 90, C_HDR_BG);
    ext_draw_utf8(578, 382, "取消", k_ramp_white, 685);
    g_draw_fb = 0;
    FW_OSD_FLUSH(0u, 0xFu);
}

static u32 mta_pct(void) {
    u32 s = mta_st.sent_bytes, tot = mta_st.total_bytes;
    if (!tot || !s) return 0u;
    if (s >= tot) return 100u;
    if (tot > 0x01000000u) { s >>= 8; tot >>= 8; }
    u32 p = (s * 100u) / tot;
    return (p > 100u) ? 100u : p;
}

static void draw_pb_mta_picker(void) {
    g_drawn_mta_st = mta_st.state;
    g_drawn_devs = mta_st.dev_count;
    u32 pct = mta_pct();
    g_drawn_pct = pct;
    AUTHOR_PB_OSD_PREP();
    FW_OSD_FLUSH(1u, 0xFu);
    FW_OSD_PLANE_SHOW(2u, 0u);
    FW_OSD_PLANE_SHOW(3u, 0u);
    FW_OSD_PLANE_SHOW(4u, 0u);
    FW_OSD_PLANE_SHOW(1u, 2u);
    g_draw_fb = pb_fb();
    ext_fill_rect(0, 0, SCREEN_W, SCREEN_H, C_BG_RIGHT);
    ext_fill_rect(0, 0, SCREEN_W, 56, C_HDR_BG);
    ext_fill_rect(0, 56, SCREEN_W, 2, C_LINE);
    ext_draw_utf8(28, 16, "安卓互传", k_ramp_white, 200);
    if (g_pb_photo_name[0])
        ext_draw_utf8(150, 16, g_pb_photo_name, k_ramp_amber, SCREEN_W - 24);

    const char *st_txt = "扫描设备 >";
    if (mta_st.state == 1u) st_txt = "扫描中 [停止]";
    else if (mta_st.state >= 2u && mta_st.state <= 3u) st_txt = "连接中 [停止]";
    else if (mta_st.state == 4u) st_txt = "发送中 [停止]";
    else if (mta_st.state == 5u && mta_st.mta_count == 0u) st_txt = "未发现 [重扫]";
    ext_draw_utf8(28, 74, "选择手机", k_ramp_white, 260);
    ext_draw_utf8(450, 74, st_txt, k_ramp_amber, SCREEN_W - 24);
    ext_fill_rect(24, 114, SCREEN_W - 48, 2, C_DIV_SUB);

    for (int i = 0; i < 2; i++) {
        int ry = 124 + i * 70;
        char lbl[32];
        int ok = mta_get_dev_label((u32)i, lbl, (int)sizeof(lbl));
        if (ok) {
            ext_draw_utf8(28, ry + 18, lbl, k_ramp_white, SCREEN_W - 140);
            ext_draw_utf8(SCREEN_W - 120, ry + 18, "发送 >", k_ramp_amber, SCREEN_W - 24);
        } else {
            ext_draw_utf8(28, ry + 18, (i == 0) ? "附近手机 #1" : "附近手机 #2", k_ramp_white, 300);
            ext_draw_utf8(SCREEN_W - 80, ry + 18, "---", k_ramp_grey, SCREEN_W - 24);
        }
        ext_fill_rect(24, ry + 66, SCREEN_W - 48, 2, C_DIV_SUB);
    }

    ext_fill_rect(30, 290, 660, 78, C_HDR_BG);
    if ((mta_st.state == 4u || mta_st.state == 5u) && mta_st.sent_bytes > 0u) {
        u32 show_pct = (mta_st.state == 5u) ? 100u : pct;
        char buf[24];
        const char *pfx = (mta_st.state == 5u) ? "发送完成 " : "发送中 ";
        int p = 0;
        while (pfx[p]) { buf[p] = pfx[p]; p++; }
        if (show_pct >= 100u) {
            buf[p++] = '1'; buf[p++] = '0'; buf[p++] = '0';
        } else if (show_pct >= 10u) {
            buf[p++] = (char)('0' + (show_pct / 10u));
            buf[p++] = (char)('0' + (show_pct % 10u));
        } else {
            buf[p++] = (char)('0' + show_pct);
        }
        buf[p++] = '%';
        buf[p] = 0;
        int hw = ext_measure_utf8(buf);
        int hx = 30 + (660 - hw) / 2;
        ext_draw_utf8(hx, 308, buf, k_ramp_amber, 680);
        ext_fill_rect(50, 348, 620, 8, C_BG_RIGHT);
        int fw = (620 * (int)show_pct) / 100;
        if (fw > 0) ext_fill_rect(50, 348, fw, 8, k_ramp_amber[2]);
    } else {
        const char *hint = "安卓互传";
        if (mta_st.state == 1u) hint = "扫描中";
        else if (mta_st.state == 2u || mta_st.state == 3u) hint = "连接中";
        else if (mta_st.state == 4u) hint = "等待接收";
        else if (mta_st.state == 6u) hint = "重试 >";
        int hw = ext_measure_utf8(hint);
        int hx = 30 + (660 - hw) / 2;
        ext_draw_utf8(hx, 316, hint, k_ramp_amber, 680);
    }

    ext_fill_rect(30, 400, 310, 62, C_HDR_BG);
    ext_draw_utf8(158, 419, "重扫", k_ramp_amber, 330);
    ext_fill_rect(380, 400, 310, 62, C_HDR_BG);
    ext_draw_utf8(508, 419, "关闭", k_ramp_white, 680);
    g_draw_fb = 0;
    FW_OSD_FLUSH(0u, 0xFu);
}

static int pb_read_touch_xy(const u32 *msg, int *ox, int *oy) {
    /* Hardware touch track used by author's ADRP (0x055F93BC..0x055F93D8) */
    u32 cnt = MEM32(0xC142459Cu);
    if (cnt >= 1u && cnt <= 32u) {
        u32 pt = MEM32(0xC142459Cu + cnt * 16u + 0x78u);
        *ox = (int)(s16)(pt & 0xFFFFu);
        *oy = (int)((s32)pt >> 16);
        return 1;
    }
    return ext_read_touch_xy(msg, ox, oy);
}

/* Native 4-callback hooks for author's Page 0x4004 (AirDrop swipe-up entry) */
void ext_4004_enter(void) {
    read_current_playback_photo();
    g_pb_mode = 1u;
    g_pb_mode_t0 = now_ms();
    g_pb_down = 0u;
    g_pb_airdrop_arg = 0xFu;
    dev_log_begin("PB");
    dev_log_str("4004_ENTER photo="); dev_log_sstr(g_pb_photo_path, 48u);
    dev_log_end(1);
}

void ext_4004_draw(u32 arg) {
    if (g_pb_mode == 3u) {
        AUTHOR_4004_DRAW(arg);
        return;
    }
    g_pb_airdrop_arg = arg;
    if (g_pb_mode == 0u) {
        read_current_playback_photo();
        g_pb_mode = 1u;
    }
    if (g_pb_mode == 1u) {
        draw_pb_chooser();
    } else if (g_pb_mode == 2u) {
        draw_pb_mta_picker();
    }
}

void ext_4004_msg(u32 ctx, const u32 *msg) {
    if (g_pb_mode == 3u) {
        AUTHOR_4004_MSG(ctx, msg);
        return;
    }
    if (!msg) return;
    u32 id = msg[2];
    if (id == 0x10054u || id == 0x10055u) {
        if (g_pb_mode == 2u)
            mta_close_session();
        clear_pb_overlay();
        g_pb_mode = 0u;
        g_pb_down = 0u;
        AUTHOR_PAGE_SWITCH(0xC09BBF58u, 0x0A00u);
        return;
    }
    if (id == 0x400D0u) {
        int x = 0, y = 0;
        if (pb_read_touch_xy(msg, &x, &y)) {
            g_pb_down = 1u;
            g_pb_down_x = x;
            g_pb_down_y = y;
        }
        return;
    }
    if (id == 0x400D1u) {
        AUTHOR_TOUCH_UP_ACK();
        int x = 0, y = 0;
        if (!pb_read_touch_xy(msg, &x, &y) || (x == 0 && y == 0)) {
            if (g_pb_down) {
                x = g_pb_down_x;
                y = g_pb_down_y;
            }
        }
        g_pb_down = 0u;
        if ((u32)(now_ms() - g_pb_mode_t0) < 250u) return;
        dev_log_begin("PB");
        dev_log_str("TAP mode="); dev_log_u32(g_pb_mode);
        dev_log_str(" x="); dev_log_s32(x);
        dev_log_str(" y="); dev_log_s32(y);
        dev_log_end(1);
        if (g_pb_mode == 1u && y >= 340 && y <= 460) {
            if (x >= 20 && x <= 260) {
                dev_wifi_force_stop();
                clear_pb_overlay();
                g_pb_mode = 3u;
                g_pb_mode_t0 = now_ms();
                dev_log_line("PB", "-> AIRDROP", 0);
                AUTHOR_4004_ENTER();
                u32 q[3];
                q[0] = 0x015F7875u;
                q[1] = g_pb_airdrop_arg;
                q[2] = 0u;
                osd_request(q);
            } else if (x >= 270 && x <= 505) {
                dev_wifi_force_stop();
                g_pb_mode = 2u;
                g_pb_mode_t0 = now_ms();
                dev_log_begin("PB");
                dev_log_str("-> MTA photo="); dev_log_sstr(g_pb_photo_path, 48u);
                dev_log_end(1);
                mta_set_target_file(g_pb_photo_path);
                mta_start_scan();
                request_pb_redraw();
            } else if (x >= 515 && x <= 700) {
                clear_pb_overlay();
                g_pb_mode = 0u;
                AUTHOR_PAGE_SWITCH(0xC09BBF58u, 0x0A00u);
            }
        } else if (g_pb_mode == 2u) {
            if (y >= 60 && y < 120) {
                if (mta_st.state >= 1u && mta_st.state <= 4u)
                    mta_stop();
                else
                    mta_start_scan();
                request_pb_redraw();
            } else if (y >= 124 && y < 264) {
                u32 idx = (u32)((y - 124) / 70);
                char tmp[8];
                if (mta_st.state < 1u || mta_st.state > 4u) {
                    if (mta_get_dev_label(idx, tmp, (int)sizeof(tmp))) {
                        g_pb_last_dev = idx;
                        mta_set_target_file(g_pb_photo_path);
                        mta_start_send_dev(0u, idx);
                        request_pb_redraw();
                    }
                }
            } else if (y >= 290 && y < 370) {
                if (mta_st.state == 6u) {
                    mta_set_target_file(g_pb_photo_path);
                    mta_start_send_dev(0u, g_pb_last_dev);
                    request_pb_redraw();
                }
            } else if (y >= 400 && y <= 470) {
                if (x < 360) {
                    if (mta_st.state >= 1u && mta_st.state <= 4u)
                        mta_stop();
                    dev_wifi_force_stop();
                    mta_start_scan();
                    request_pb_redraw();
                } else {
                    mta_close_session();
                    clear_pb_overlay();
                    g_pb_mode = 0u;
                    AUTHOR_PAGE_SWITCH(0xC09BBF58u, 0x0A00u);
                }
            }
        }
        return;
    }
}

void ext_4004_exit(void) {
    if (g_pb_mode == 3u) {
        AUTHOR_4004_EXIT();
    } else {
        mta_close_session();
        clear_pb_overlay();
    }
    g_pb_mode = 0u;
    g_pb_down = 0u;
}

static u32 ext_global_msg(u32 ctx, const u32 *msg) {
    if (msg) {
        u32 id = msg[2];
        if (id == 0x4Au) {
            dev_log_begin("USB_NB");
            dev_log_str("eat_usb_ui msg="); dev_log_hex(id);
            dev_log_end(1);
            return 0u;
        }
        {
            u32 paddr = PAGE_NOW;
            if (paddr && MEM32(paddr) == 0x1D00u) {
                if (id == 0x10054u || id == 0x400D1u) {
                    dev_log_line("USB_NB", "1D00_EXIT -> 0B00", 1);
                    if (m1_wifi_state() > 0) dev_keep_wifi = 1u;
                    AUTHOR_PAGE_SWITCH(0xC09BBF58u, PAGE_SETTINGS);
                    MEM32(0xC14E1250u) = 0u;
                    return 0u;
                }
                if (id == 0x10055u || id == 0x20077u || id == 0x400D0u)
                    return 0u;
            }
        }
    }
    if (msg && in_0b00_new_ui()) {
        u32 id = msg[2];
        u32 sub = AUTHOR_MENU_SUB;
        if (g_panel_open) {
            if (id == 0x10054u || id == 0x10055u) {
                dev_log_begin("UI");
                dev_log_str("CIRCLE_KEY id="); dev_log_hex(id);
                dev_log_end(0);
                close_pane_and_restore();
                return 0u;
            }
            if (id == 0x400D0u) {
                int x = 0, y = 0;
                if (ext_read_touch_xy(msg, &x, &y)) {
                    if (x >= PANE_X) {
                        g_down_in_ext = 1u;
                        g_down_x = x;
                        g_down_y = y;
                        log_ui_tap(id, x, y, sub, 1u);
                        return 0u;
                    }
                    /* Tapping left sidebar switches category tab immediately */
                    g_panel_open = 0u;
                    g_down_in_ext = 0u;
                }
            } else if (id == 0x400D1u) {
                if (g_down_in_ext) {
                    int x = g_down_x, y = g_down_y;
                    int rx = 0, ry = 0;
                    g_down_in_ext = 0u;
                    if (ext_read_touch_xy(msg, &rx, &ry) && (rx != 0 || ry != 0)) {
                        x = rx;
                        y = ry;
                    }
                    log_ui_tap(id, x, y, sub, 1u);
                    handle_settings_click(x, y);
                    return 0u;
                }
            } else if (id >= 0x400D2u && id <= 0x400DBu) {
                int x = 0, y = 0;
                if (g_down_in_ext || (ext_read_touch_xy(msg, &x, &y) && x >= PANE_X))
                    return 0u;
            }
        } else if (sub == SUB_BASIC_SETTINGS) {
            if (id == 0x400D0u) {
                int x = 0, y = 0;
                if (ext_read_touch_xy(msg, &x, &y) && in_btn(x, y)) {
                    g_down_in_ext = 1u;
                    g_down_x = x;
                    g_down_y = y;
                    log_ui_tap(id, x, y, sub, 0u);
                    return 0u;
                }
            } else if (id == 0x400D1u) {
                if (g_down_in_ext) {
                    int x = g_down_x, y = g_down_y;
                    int rx = 0, ry = 0;
                    g_down_in_ext = 0u;
                    if (ext_read_touch_xy(msg, &rx, &ry) && (rx != 0 || ry != 0)) {
                        x = rx;
                        y = ry;
                    }
                    log_ui_tap(id, x, y, sub, 0u);
                    handle_settings_click(x, y);
                    return 0u;
                }
                g_set_draw_countdown = 3u;
            } else if (id >= 0x400D2u && id <= 0x400DBu) {
                int x = 0, y = 0;
                if (g_down_in_ext || (ext_read_touch_xy(msg, &x, &y) && in_btn(x, y)))
                    return 0u;
            }
        } else if (sub == SUB_CONN_SETTINGS) {
            if (id == 0x400D0u) {
                int x = 0, y = 0;
                if (ext_read_touch_xy(msg, &x, &y) && x >= PANE_X && x < ENTRY_RIGHT && y >= 410 && y < 480) {
                    g_down_in_ext = 1u;
                    return 0u;
                }
            } else if (id == 0x400D1u && g_down_in_ext) {
                g_down_in_ext = 0u;
                if (m1_wifi_state() > 0) {
                    dev_wifi_force_stop();
                    request_redraw();
                }
                return 0u;
            }
        } else if (id == 0x400D1u || id == 0x400D6u) {
            g_set_draw_countdown = 2u;
        }
    }
    if (g_orig_global_msg)
        return ((fn_global_msg_t)g_orig_global_msg)(ctx, msg);
    return 1u;
}

/* ----------------------------------------------------------- Dynamic hooks & tick */
static void ensure_dynamic_hooks(void) {
    u32 web_target = (u32)ext_web_v;
    u32 want_web = encode_branch(B_OP, 0x14F5B0u, web_target);
    u32 cur_web = MEM32(VIEW + 0x14F5B0u);

    u32 pmsg_target = (u32)ext_pmsg_v;
    u32 want_pmsg = encode_branch(B_OP, 0x132D9Cu, pmsg_target);
    u32 cur_pmsg = MEM32(VIEW + 0x132D9Cu);

    u32 cur_gmsg = MEM32(GLOBAL_MSG_PTR);
    int gmsg_diff = (cur_gmsg && cur_gmsg != (u32)ext_global_msg);

    if (!gmsg_diff && cur_web == want_web && cur_pmsg == want_pmsg)
        return;

    dis_dsp();
    if (gmsg_diff) {
        g_orig_global_msg = cur_gmsg;
        MEM32(GLOBAL_MSG_PTR) = (u32)ext_global_msg;
        dcache_drop(GLOBAL_MSG_PTR & 0x0FFFFFFFu, (GLOBAL_MSG_PTR & 0x0FFFFFFFu) + 3u);
    }
    if (cur_web != want_web) {
        u32 t = decode_branch_target(0x14F5B0u, cur_web);
        if (t && t != web_target) g_orig_web = t;
        else if (cur_web == OLD_WEB) g_orig_web = 0u;
        MEM32(VIEW + 0x14F5B0u) = want_web;
        dcache_drop(0x14F5B0u, 0x14F5B3u);
    }
    if (cur_pmsg != want_pmsg) {
        u32 t = decode_branch_target(0x132D9Cu, cur_pmsg);
        if (t && t != pmsg_target) g_orig_pmsg = t;
        else if (cur_pmsg == OLD_PMSG) g_orig_pmsg = 0u;
        MEM32(VIEW + 0x132D9Cu) = want_pmsg;
        dcache_drop(0x132D9Cu, 0x132D9Fu);
    }
    icache_flush();
    ena_dsp();
}

void ext_tick(void) {
    if (g_pb_mode == 3u) return;
    if (!g_logged_tick) {
        g_logged_tick = 1u;
        blog_str("[5] EXT_TICK page="); blog_hex(PAGE_NOW); blog_nl();
        dev_log_begin("BOOT");
        dev_log_str("[5] EXT_TICK page="); dev_log_hex(PAGE_NOW);
        dev_log_str(" gmsg="); dev_log_hex(g_orig_global_msg);
        dev_log_end(1);
    }
    u32 t = now_ms();
    u32 restarted = (t < g_last_ms) ? 1u : 0u;
    g_last_ms = t;

    ensure_dynamic_hooks();
    if (MEM32(0xC14E1250u) == 0xFFFFFFFFu) MEM32(0xC14E1250u) = 0u;
    mta_tick(restarted);

    if (g_pb_mode == 2u) {
        u32 paddr = PAGE_NOW;
        u32 pid = paddr ? MEM32(paddr) : 0u;
        if (pid != g_pb_last_pid ||
            mta_st.state != g_drawn_mta_st ||
            mta_st.dev_count != g_drawn_devs ||
            (mta_st.state == 4u && mta_pct() != g_drawn_pct)) {
            g_pb_last_pid = pid;
            request_pb_redraw();
        }
    }

    if (in_0b00_new_ui()) {
        if (MEM32(0xC14E1250u) != 0u) MEM32(0xC14E1250u) = 0u;
        u32 tab = AUTHOR_MENU_TAB;
        u32 sub = AUTHOR_MENU_SUB;
        if (!g_in_settings || tab != g_last_tab || sub != g_last_sub) {
            if (sub != g_last_sub && g_panel_open)
                g_panel_open = 0u;
            g_in_settings = 1u;
            g_last_tab = tab;
            g_last_sub = sub;
            if (sub == SUB_BASIC_SETTINGS || sub == SUB_CONN_SETTINGS)
                g_set_draw_countdown = 3u;
            dev_log_begin("UI_SET");
            dev_log_str("tab="); dev_log_u32(tab);
            dev_log_str(" sub="); dev_log_hex(sub);
            dev_log_str(" plane="); dev_log_u32(AUTHOR_OSD_PLANE);
            dev_log_end(0);
        }

        volatile u8 *fb = menu_fb();
        u32 since = t - g_last_redraw_ms;
        int wst_now = m1_wifi_state();
        if (g_panel_open) {
            int wiped = (fb && fb[30 * SCREEN_W + PANE_X + 4] != C_HDR_BG);
            if ((wiped && since >= 200u) ||
                mta_st.state != g_drawn_mta_st ||
                mta_st.dev_count != g_drawn_devs ||
                wst_now != g_drawn_wst) {
                request_redraw();
            }
        } else if (sub == SUB_BASIC_SETTINGS) {
            int wiped = (fb && fb[(BTN_Y + BTN_H - 2) * SCREEN_W + TEXT_X + 10] != C_DIV_SUB);
            if (g_set_draw_countdown > 0u) {
                g_set_draw_countdown--;
                request_redraw();
            } else if (wiped && since >= 200u) {
                request_redraw();
            }
        } else if (sub == SUB_CONN_SETTINGS) {
            int wiped = (fb && fb[410 * SCREEN_W + TEXT_X + 10] != C_DIV_SUB);
            if (g_set_draw_countdown > 0u) {
                g_set_draw_countdown--;
                request_redraw();
            } else if ((wiped && since >= 200u) || wst_now != g_drawn_wst) {
                request_redraw();
            }
        }
    } else {
        if (g_in_settings) {
            u32 paddr = PAGE_NOW;
            u32 pid = paddr ? MEM32(paddr) : ~0u;
            dev_log_begin("UI_SET");
            dev_log_str("leave pid="); dev_log_hex(pid);
            dev_log_str(" sub="); dev_log_hex(AUTHOR_MENU_SUB);
            dev_log_end(0);
        }
        g_in_settings = 0u;
        g_last_tab = ~0u;
        g_last_sub = ~0u;
        g_set_draw_countdown = 0u;
        g_need_full_restore = 0u;
        g_panel_open = 0u;
        g_down_in_ext = 0u;
    }
}

int ext_http_filter(const u32 *m) {
    if (!m) return 0;
    return dev_http_request(m[1], (const char *)m[2]);
}

int ext_pmsg_filter(const u32 *msg) {
    if (!msg) return 0;
    /* Live View stays 100% original 3.2+ UI; filter HDMI switch events only */
    return (int)dev_photo_msg_filter(msg[2]);
}

/* Veneers chaining cleanly to author's 3.2+ handlers without clobbering any register */
__asm__(
    ".text\n"
    ".global ext_tick_v\n"
    "ext_tick_v:\n"
    "  push {r0-r3, r12, lr}\n"
    "  bl ext_tick\n"
    "  pop {r0-r3, r12, lr}\n"
    "  b author_tick_v\n"

    ".global ext_web_v\n"
    "ext_web_v:\n"
    "  mov r0, r4\n"
    "  bl ext_http_filter\n"
    "  cmp r0, #0\n"
    "  popne {r0, r4, r5, r6, pc}\n"
    "  ldr r12, =g_orig_web\n"
    "  ldr r12, [r12]\n"
    "  cmp r12, #0\n"
    "  bxne r12\n"
    "  ldr r0, [r4, #8]\n"
    "  ldr pc, =0x0014F5B4\n"

    ".global ext_pmsg_v\n"
    "ext_pmsg_v:\n"
    "  push {r0-r3, r12, lr}\n"
    "  mov r0, r1\n"
    "  bl ext_pmsg_filter\n"
    "  cmp r0, #0\n"
    "  pop {r0-r3, r12, lr}\n"
    "  bxne lr\n"
    "  ldr r12, =g_orig_pmsg\n"
    "  ldr r12, [r12]\n"
    "  cmp r12, #0\n"
    "  bxne r12\n"
    "  push {r4, r5, r6, r7, sl, lr}\n"
    "  ldr pc, =0x00132DA0\n"
    ".ltorg\n"
);

static void ext_wait_worker(u32 *arg) {
    (void)arg;
    u32 want_tick = encode_branch(BL_OP, 0x0262F8u, (u32)author_tick_v);
    u32 cur = 0u;
    int ready = 0;

    for (int i = 0; i < 50; i++) {
        cur = MEM32(VIEW + 0x0262F8u);
        if (cur == want_tick) {
            ready = 1;
            break;
        }
        if (i == 0 || i == 5 || i == 15 || i == 49) {
            blog_str("[2] WAIT i="); blog_hex((u32)i);
            blog_str(" tick="); blog_hex(cur);
            blog_nl();
            blog_flush();
        }
        dly_tsk(200);
    }

    if (!ready) {
        blog_str("[3] TIMEOUT tick="); blog_hex(cur); blog_nl();
        blog_flush();
        return;
    }

    dly_tsk(300);

    blog_str("[3] AUTHOR_READY tick="); blog_hex(MEM32(VIEW + 0x0262F8u));
    blog_str(" web="); blog_hex(MEM32(VIEW + 0x14F5B0u));
    blog_str(" pmsg="); blog_hex(MEM32(VIEW + 0x132D9Cu));
    blog_str(" gmsg="); blog_hex(MEM32(GLOBAL_MSG_PTR));
    blog_nl();
    blog_flush();
    dev_log_begin("BOOT");
    dev_log_str("[3] AUTHOR_READY web="); dev_log_hex(MEM32(VIEW + 0x14F5B0u));
    dev_log_str(" pmsg="); dev_log_hex(MEM32(VIEW + 0x132D9Cu));
    dev_log_str(" gmsg="); dev_log_hex(MEM32(GLOBAL_MSG_PTR));
    dev_log_end(1);

    dis_dsp();
    MEM32(VIEW + 0x0262F8u) = encode_branch(BL_OP, 0x0262F8u, (u32)ext_tick_v);
    dcache_drop(0x0262F8u, 0x0262FBu);
    icache_flush();
    ena_dsp();

    ensure_dynamic_hooks();

    blog_str("[4] HOOKS_INSTALLED OK cpu2="); blog_hex(g_cpu2_rc);
    blog_str(" usb="); blog_hex(MEM32(VIEW + 0x0B4D14u));
    blog_nl();
    blog_flush();
    dev_log_begin("BOOT");
    dev_log_str("[4] HOOKS_INSTALLED cpu2="); dev_log_hex(g_cpu2_rc);
    dev_log_str(" usb="); dev_log_hex(MEM32(VIEW + 0x0B4D14u));
    dev_log_str(" orig_gmsg="); dev_log_hex(g_orig_global_msg);
    dev_log_end(1);
}

static void patch_word(u32 addr, u32 old_w, u32 new_w) {
    if (MEM32(VIEW + addr) == old_w) {
        MEM32(VIEW + addr) = new_w;
        dcache_drop(addr, addr + 3u);
    }
}

static void patch_br(u32 addr, u32 old_w, u32 op, u32 dst) {
    patch_word(addr, old_w, encode_branch(op, addr, dst));
}

void ext_begin(void) {
    for (volatile u32 *p = (volatile u32 *)EXT_BSS; p < (volatile u32 *)(EXT_BSS + EXT_BSS_SIZE); p++)
        *p = 0u;

    blog_str("[1] EXT_BEGIN tick="); blog_hex(MEM32(VIEW + 0x0262F8u));
    blog_str(" bar="); blog_hex(MEM32(VIEW + 0x12A324u));
    blog_str(" tap="); blog_hex(MEM32(VIEW + 0x1320C0u));
    blog_nl();
    blog_flush();

    g_cpu2_rc = 0u; /* Leave CPU2 100% stock at boot for AirDrop compatibility */
    /* Hook native USB mode selector byte read at 0x000B1958 (ldrb r0, [r3, #0xc]) */
    static const u32 k_wp[][3] = {
        {0x2ED74Cu, OLD_EP0_OUT_ACK,    ARM_NOP},
        {0x2ED2C0u, OLD_EP_WAIT_MSK,    NEW_EP_WAIT_MSK},
        {0x0B4DB0u, OLD_UVC_PID,        NEW_UVC_PID},
        {0x0AAEF8u, OLD_WIFI_USB_CMP,   NEW_WIFI_USB_CMP},
        {0x02AD98u, OLD_VBUS_REBOOT,    NEW_VBUS_REBOOT},
        {0x0B4C00u, OLD_USBTASK_REBOOT, NEW_USBTASK_REBOOT},
        {0x0267B0u, OLD_TOUCH_USB,      NEW_TOUCH_USB},
        {0x0267DCu, OLD_TOUCH_USB,      NEW_TOUCH_USB},
        {0x129138u, OLD_LV_1D02_A,      NEW_LV_1D02_A},
        {0x128E38u, OLD_LV_1D02_B,      NEW_LV_1D02_B},
        {0x150988u, 0xE92D4030u,        0xE12FFF1Eu},
        {0x12A3F8u, 0x0AFFFF5Au,        0xEAFFFF5Au},
        {0x12AAC8u, 0x0A000001u,        0xEA000001u},
        {0x025C40u, 0xEB01F11Fu,        ARM_NOP},
        {0x025C44u, 0xEB020E1Fu,        ARM_NOP},
        {0x14E198u, 0xE3A00000u,        0xEA000085u},
    };
    dis_dsp();
    patch_br(0x0B1958u, OLD_USB_SEL,     BL_OP,   (u32)usb_sel_v);
    patch_br(0x0B1C40u, OLD_USB_PLUG,    B_OP,    (u32)usb_plug_v);
    patch_br(0x0B1CC8u, OLD_USB_UNPLUG,  B_OP,    (u32)usb_unplug_v);
    patch_br(0x150AACu, OLD_USB_UI,      B_OP,    (u32)usb_ui_v);
    patch_br(0x1862D4u, OLD_1D00_OPEN,   B_OP,    (u32)usb_1d00_v);
    patch_br(0x14930Cu, OLD_PGSW,        B_OP,    (u32)usb_pgsw_v);
    patch_br(0x1639ECu, OLD_WIFI_STOP,   B_OP,    (u32)wifi_stop_v);
    patch_br(0x185F00u, OLD_1D00_WSESS,  BL_OP,   (u32)dev_wifi_sess_guard);
    patch_br(0x30B958u, OLD_UVC_EP0_GET, BL_OP,   (u32)dev_uvc_ep0_hook);
    patch_br(0x30B988u, OLD_UVC_EP0_SET, BL_OP,   (u32)dev_uvc_ep0_hook);
    patch_br(0x2EC26Cu, OLD_USB_SETUP,   BL_OP,   (u32)dev_usb_setup_hook);
    patch_br(0x015DD4u, OLD_UVC_TX,      BL_OP,   (u32)dev_uvc_tx_hook);
    patch_br(0x2FEEA8u, OLD_UVC_CFG_BL,  BL_OP,   (u32)dev_uvc_cfgdesc_hook);
    for (u32 i = 0u; i < (sizeof(k_wp) / sizeof(k_wp[0])); i++)
        patch_word(k_wp[i][0], k_wp[i][1], k_wp[i][2]);
    if (MEM32(VIEW + 0x85D94Cu) == OLD_UVC_FRM_W) {
        MEM32(VIEW + 0x85D94Cu) = 0xD0050000u; /* wWidth=1280 (0x0500), wHeight_lo=0xD0 */
        MEM32(VIEW + 0x85D950u) = 0xC2000002u; /* wHeight_hi=0x02 (720), dwMinBitRate=0x01C20000 */
        MEM32(VIEW + 0x85D954u) = 0x84000001u; /* dwMaxBitRate=0x03840000 */
        MEM32(VIEW + 0x85D958u) = 0x01FC0003u; /* dwMaxVideoFrameBufferSize=0x0001FC00 */
        dcache_drop(0x85D94Cu, 0x85D95Bu);
    }
    if (MEM32(VIEW + 0x54B188u) == OLD_UVC_TBL0) {
        MEM32(VIEW + 0x54B188u) = 0x00020002u; /* numFormats=2, numFrames=2 */
        MEM32(VIEW + 0x54B18Cu) = 0x02800500u; /* w1=1280, w2=640 */
        MEM32(VIEW + 0x54B194u) = 0x02D00000u; /* h1=720 */
        MEM32(VIEW + 0x54B198u) = 0x007801E0u; /* h2=480 */
        MEM32(VIEW + 0x54B1A0u) = 0x01680000u; /* maxBR1 = 96KB*8*30 */
        MEM32(VIEW + 0x54B1A4u) = 0x00BB8000u; /* maxBR2 = 50KB*8*30 */
        MEM32(VIEW + 0x54B1B4u) = 0x00BB8000u; /* minBR1 = 50KB*8*30 */
        MEM32(VIEW + 0x54B1B8u) = 0x005DC000u; /* minBR2 = 25KB*8*30 */
        MEM32(VIEW + 0x54B1C8u) = 0x00018000u; /* maxFS1 = 96 KB */
        MEM32(VIEW + 0x54B1CCu) = 0x0000C800u; /* maxFS2 = 50 KB */
        MEM32(VIEW + 0x54B1DCu) = 0x0000C800u; /* minFS1 = 50 KB */
        MEM32(VIEW + 0x54B1E0u) = 0x00006400u; /* minFS2 = 25 KB */
        dcache_drop(0x54B188u, 0x54B1E3u);
    }
    icache_flush();
    ena_dsp();

    dev_log_begin("BOOT");
    dev_log_str("[1] EXT_BEGIN cpu2_rc="); dev_log_hex(g_cpu2_rc);
    dev_log_str(" usb_insn="); dev_log_hex(MEM32(VIEW + 0x0B4D14u));
    dev_log_str(" plug="); dev_log_hex(MEM32(VIEW + 0x0B1C40u));
    dev_log_str(" uui="); dev_log_hex(MEM32(VIEW + 0x150AACu));
    dev_log_str(" ep0a="); dev_log_hex(MEM32(VIEW + 0x2ED74Cu));
    dev_log_end(1);

    u32 a = 0;
    file_job(ext_wait_worker, &a, 4);
}
