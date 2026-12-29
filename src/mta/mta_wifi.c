#include "mta_wifi.h"
#include "mta_crypto.h"
#include "mta_dev.h"

#define VIEW             0x40000000u
#define MEM32(a)         (*(volatile uint32_t *)(a))
#define MEM8(a)          (*(volatile uint8_t *)(a))

#define WIFI_CTX_ADDR      0xC1434548u
#define WIFI_STOPPING_ADDR 0xC143454Cu
#define WIFI_STATE_ADDR    0xC1434550u
#define WIFI_SSID_ADDR     0xC1434554u
#define WIFI_PSK_ADDR      0xC1434575u
#define WIFI_ACTIVE_BYTE   0xC15149DAu
#define WIFI_MAC_ADDR      0xC1557774u

/* CPU2 Broadcom BCM43430A1 image in CPU1 DRAM (copied to 0xDFC90000 by 0x42EB90) */
#define CPU2_HOOK_CPU1   0x0047FA08u  /* CPU2 0xDFCCEC08: bl #0xdfcd23e0 (closednet) */
#define CPU2_ORIG_WORD   0xEB000DF4u
#define CPU2_PATCH_WORD  0xEB02A021u  /* bl #0xdfd76c94 */
#define CPU2_CODE_CPU1   0x00527A94u  /* CPU2 0xDFD76C94 (216 B, 54 words, ends at 0xDFD76D6B) */
#define CPU2_TMPL_CPU1   0x00527B70u  /* CPU2 0xDFD76D70 (119 B combined iecount=2 P2P+GroupID+WPS2 vndr_ie_setbuf_t) */
#define CPU2_STAT_CPU1   0x00527BE8u  /* CPU2 0xDFD76DE8 (24 B status + enable word) */
#define CPU2_STAT_ADDR   0x5FD76DE8u  /* CPU1 uncached view of CPU2 0xDFD76DE8 (addr - 0x80000000) */
#define CPU2_LIVE_HOOK   0x5FCCEC08u  /* CPU1 uncached view of live CPU2 0xDFCCEC08 */
#define CPU2_LIVE_CODE   0x5FD76C94u  /* CPU1 uncached view of live CPU2 0xDFD76C94 */
#define CPU2_LIVE_TMPL   0x5FD76D70u  /* CPU1 uncached view of live CPU2 0xDFD76D70 */
#define CPU2_LIVE_STAT   0x5FD76DE8u  /* CPU1 uncached view of live CPU2 0xDFD76DE8 */
#define CPU2_EN_CPU1     0x00527BFCu  /* CPU2 0xDFD76DFC (status word [5]: p2p_enable) */
#define CPU2_EN_ADDR     0x5FD76DFCu  /* CPU1 uncached view of CPU2 0xDFD76DFC */
#define CPU2_P2P_MAGIC   0x50325021u  /* "P2P!" */

extern void dcache_drop(uint32_t a, uint32_t b);

typedef int  (*fn_wifi_state_t)(void);
typedef void (*fn_wifi_start_t)(int);
typedef void (*fn_wifi_stop_t)(void);
typedef void (*fn_wifi_restore_t)(void);
typedef void (*fn_wifi_worker_start_t)(const void *req);
typedef int  (*fn_bcm_iovar_t)(const char *name, void *data, uint32_t data_len, uint8_t is_set, uint8_t if_idx);

#define FW_WIFI_STATE        ((fn_wifi_state_t)0x00163A54u)
#define FW_WIFI_START        ((fn_wifi_start_t)0x00163858u)
#define FW_WIFI_STOP         ((fn_wifi_stop_t)0x001639ECu)
#define FW_WIFI_RESTORE      ((fn_wifi_restore_t)0x00163620u)
#define FW_WIFI_WORKER_START ((fn_wifi_worker_start_t)0x00024BE8u)
#define FW_WIFI_START_CB     0x001637A0u
#define FW_BCM_IOVAR         ((fn_bcm_iovar_t)0x00435150u)

/* Capstone-verified gated ARM32 hook placed at CPU2 0xDFD76C94..0xDFD76D6B (54 words):
 *   1. Calls original closednet(r0, r1, r2); aborts on non-zero return.
 *   2. Invalidates D-cache line 0xDFD76DE0, reads p2p_enable at [0xDFD76DFC];
 *      returns immediately unless == "P2P!" (0x50325021).
 *   3. Queries "chanspec" (0xDFCDEF80) via bcm_iovar(0xDFCD100C) -> r5.
 *   4. Queries "cur_etheraddr" (0xDFCDEE50); patches 6-byte MAC into 0xDFD76D70 at
 *      offsets +26 (0x03 DevID), +35 (0x0D DevInfo), and +63 (0x0F P2P Group ID).
 *   5. Calls bcm_bsscfg_iovar(0xDFCD1258, "vndr_ie", 0xDFD76D70, 119, 1, 0, 0)
 *      injecting iecount=2 (P2P GO 0x02+0x03+0x0D+0x0F + WPS 2.0 00:50:F2:04 w/ 0x1049).
 *   6. Writes status [rc_bss, calls+1, chanspec, rc_mac, magic="P2P!"] to 0xDFD76DE8. */
static const uint32_t k_cpu2_p2p_hook[54] = {
    0xE92D43F0u, 0xE24DD010u, 0xEBFD6DCFu, 0xE1B04000u, 0x1A00002Bu, 0xE28F6F4Eu,
    0xEE076F36u, 0xEE074F9Au, 0xE5961014u, 0xE59F80A4u, 0xE1510008u, 0x1A000024u,
    0xE59F909Cu, 0xE58D4000u, 0xE58D4004u, 0xE2890E13u, 0xE28D1004u, 0xE3A02004u,
    0xE1A03004u, 0xEBFD68C9u, 0xE59D5004u, 0xE1A00009u, 0xE28D1008u, 0xE3A02006u,
    0xE1A03004u, 0xEBFD68C3u, 0xE1B07000u, 0x1A000009u, 0xE28F0064u, 0xE28D1008u,
    0xE3A02006u, 0xE4D13001u, 0xE5C0301Au, 0xE5C03023u, 0xE5C0303Fu, 0xE2800001u,
    0xE2522001u, 0x1AFFFFF8u, 0xE58D4004u, 0xE289006Cu, 0xE28F1034u, 0xE3A02077u,
    0xE3A03001u, 0xEBFD6944u, 0xE5962004u, 0xE2822001u, 0xE88601A5u, 0xEE076F3Au,
    0xEE074F9Au, 0xE1A00004u, 0xE28DD010u, 0xE8BD83F0u, 0x50325021u, 0xDFCDEE50u,
};

/* 119-byte combined iecount=2 vndr_ie_setbuf_t:
 *   Item 0 (75 B): P2P GO IE (0xDD len=69 OUI=50:6F:9A:09) =
 *                  0x02 Cap + 0x03 DevID (+26) + 0x0D DevInfo (+35, "YIM1") + 0x0F GroupID (+63, "DIRECT-M1-YIM1")
 *   Item 1 (36 B): WPS 2.0 IE (0xDD len=30 OUI=00:50:F2:04) =
 *                  Ver/State/Cfg/WFA-Ext 0x1049 (WPS 2.0) */
static const uint8_t k_p2p_ie_tmpl[119] = {
    0x61u, 0x64u, 0x64u, 0x00u, 0x02u, 0x00u, 0x00u, 0x00u, 0x03u, 0x00u, 0x00u, 0x00u,
    0xDDu, 0x45u, 0x50u, 0x6Fu, 0x9Au, 0x09u, 0x02u, 0x02u, 0x00u, 0x25u, 0x01u, 0x03u,
    0x06u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x0Du, 0x19u, 0x00u, 0x00u,
    0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x01u, 0x88u, 0x00u, 0x0Au, 0x00u, 0x50u, 0xF2u,
    0x04u, 0x00u, 0x05u, 0x00u, 0x10u, 0x11u, 0x00u, 0x04u, 0x59u, 0x49u, 0x4Du, 0x31u,
    0x0Fu, 0x14u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x44u, 0x49u, 0x52u,
    0x45u, 0x43u, 0x54u, 0x2Du, 0x4Du, 0x31u, 0x2Du, 0x59u, 0x49u, 0x4Du, 0x31u, 0x03u,
    0x00u, 0x00u, 0x00u, 0xDDu, 0x1Eu, 0x00u, 0x50u, 0xF2u, 0x04u, 0x10u, 0x4Au, 0x00u,
    0x01u, 0x10u, 0x10u, 0x44u, 0x00u, 0x01u, 0x02u, 0x10u, 0x08u, 0x00u, 0x02u, 0x01u,
    0x88u, 0x10u, 0x49u, 0x00u, 0x06u, 0x00u, 0x37u, 0x2Au, 0x00u, 0x01u, 0x20u,
};

int m1_wifi_install_cpu2_p2p_hook(void) {
    int rc = 0;
    uint32_t w = MEM32(VIEW + CPU2_HOOK_CPU1);
    if (w == CPU2_ORIG_WORD) {
        for (uint32_t i = 0; i < 54u; i++)
            MEM32(VIEW + CPU2_CODE_CPU1 + i * 4u) = k_cpu2_p2p_hook[i];
        for (uint32_t i = 0; i < 119u; i++)
            MEM8(VIEW + CPU2_TMPL_CPU1 + i) = k_p2p_ie_tmpl[i];
        for (uint32_t i = 0; i < 6u; i++)
            MEM32(VIEW + CPU2_STAT_CPU1 + i * 4u) = 0u;
        MEM32(VIEW + CPU2_HOOK_CPU1) = CPU2_PATCH_WORD;
        dcache_drop(CPU2_HOOK_CPU1, CPU2_HOOK_CPU1 + 3u);
        dcache_drop(CPU2_CODE_CPU1, CPU2_CODE_CPU1 + (0x16Cu - 1u));
        rc = 1;
    } else if (w == CPU2_PATCH_WORD) {
        rc = 2;
    } else {
        rc = -1;
    }

    /* Also patch live CPU2 RAM directly when CPU2 has already booted (0xC0A02100 != 0) */
    if (MEM32(0xC0A02100u) != 0u) {
        uint32_t lw = MEM32(CPU2_LIVE_HOOK);
        if (lw == CPU2_ORIG_WORD) {
            for (uint32_t i = 0; i < 54u; i++)
                MEM32(CPU2_LIVE_CODE + i * 4u) = k_cpu2_p2p_hook[i];
            for (uint32_t i = 0; i < 119u; i++)
                MEM8(CPU2_LIVE_TMPL + i) = k_p2p_ie_tmpl[i];
            for (uint32_t i = 0; i < 6u; i++)
                MEM32(CPU2_LIVE_STAT + i * 4u) = 0u;
            MEM32(CPU2_LIVE_HOOK) = CPU2_PATCH_WORD;
            rc = 1;
        } else if (lw == CPU2_PATCH_WORD && rc <= 0) {
            rc = 2;
        }
    }
    return rc;
}

void m1_wifi_set_p2p_enable(int enable) {
    uint32_t val = enable ? CPU2_P2P_MAGIC : 0u;
    MEM32(VIEW + CPU2_EN_CPU1) = val;
    dcache_drop(CPU2_EN_CPU1, CPU2_EN_CPU1 + 3u);
    if (MEM32(0xC0A02100u) != 0u)
        MEM32(CPU2_EN_ADDR) = val;
}

void m1_wifi_uninstall_cpu2_p2p_hook(void) {
    m1_wifi_set_p2p_enable(0);
    if (MEM32(VIEW + CPU2_HOOK_CPU1) == CPU2_PATCH_WORD) {
        MEM32(VIEW + CPU2_HOOK_CPU1) = CPU2_ORIG_WORD;
    }
    for (uint32_t i = 0; i < 54u; i++)
        MEM32(VIEW + CPU2_CODE_CPU1 + i * 4u) = 0u;
    for (uint32_t i = 0; i < 119u; i++)
        MEM8(VIEW + CPU2_TMPL_CPU1 + i) = 0u;
    for (uint32_t i = 0; i < 6u; i++)
        MEM32(VIEW + CPU2_STAT_CPU1 + i * 4u) = 0u;

    dcache_drop(CPU2_HOOK_CPU1, CPU2_HOOK_CPU1 + 3u);
    dcache_drop(CPU2_CODE_CPU1, CPU2_CODE_CPU1 + (0x16Cu - 1u));

    if (MEM32(0xC0A02100u) != 0u) {
        if (MEM32(CPU2_LIVE_HOOK) == CPU2_PATCH_WORD)
            MEM32(CPU2_LIVE_HOOK) = CPU2_ORIG_WORD;
        for (uint32_t i = 0; i < 54u; i++)
            MEM32(CPU2_LIVE_CODE + i * 4u) = 0u;
        for (uint32_t i = 0; i < 119u; i++)
            MEM8(CPU2_LIVE_TMPL + i) = 0u;
        for (uint32_t i = 0; i < 6u; i++)
            MEM32(CPU2_LIVE_STAT + i * 4u) = 0u;
    }
}

void m1_wifi_get_cpu2_p2p_status(uint32_t out[7]) {
    if (!out) return;
    /* CPU2 writes [0]=rc_bss, [1]=calls, [2]=chanspec, [3]=rc_mac, [4]=magic, [5]=p2p_en */
    const volatile uint32_t *s = (const volatile uint32_t *)CPU2_STAT_ADDR;
    out[0] = s[4]; /* magic */
    out[1] = s[1]; /* calls */
    out[2] = s[0]; /* rc_bss */
    out[3] = s[2]; /* chanspec */
    out[4] = s[3]; /* rc_mac */
    out[5] = s[5]; /* p2p_en */
    out[6] = 0u;
}

uint32_t m1_wifi_get_freq_mhz(void) {
    const volatile uint32_t *s = (const volatile uint32_t *)CPU2_STAT_ADDR;
    uint32_t cs = s[2];
    uint32_t ch = cs & 0xFFu;
    if (ch >= 1u && ch <= 13u) return 2407u + ch * 5u;
    if (ch == 14u) return 2484u;
    return 2412u; /* fallback Ch 1 (2412 MHz) */
}

int m1_wifi_state(void) {
    return FW_WIFI_STATE();
}

int m1_wifi_is_stopping(void) {
    return (MEM32(WIFI_STOPPING_ADDR) == 1u) ? 1 : 0;
}

int m1_wifi_start_ap(const char *ssid, const char *psk) {
    int st = FW_WIFI_STATE();
    int is_p2p = (ssid && mta_strncmp(ssid, "DIRECT-", 7) == 0) ? 1 : 0;
    dev_log_begin("WIFI");
    dev_log_str("ap_start ssid="); dev_log_sstr(ssid, 32u);
    dev_log_str(" cur_st="); dev_log_s32(st);
    dev_log_str(" p2p_en="); dev_log_s32(is_p2p);
    dev_log_end(1);
    if (st != 0 || MEM32(WIFI_CTX_ADDR) == 1u) return 0;
    if (is_p2p) {
        m1_wifi_install_cpu2_p2p_hook();
        m1_wifi_set_p2p_enable(1);
    } else {
        m1_wifi_uninstall_cpu2_p2p_hook();
    }
    /* Headless SoftAP start (bypasses FW_WIFI_START's 0x001862D4(2) page switch to QR page 0x1D00).
     * Do NOT set 0xC15149DA=1: GUI dispatcher 0x00149870 drops all touch/keys while it is 1. */
    MEM32(WIFI_CTX_ADDR) = 1u;
    MEM32(WIFI_STATE_ADDR) = 1u;
    uint8_t req[0x6C];
    mta_memset(req, 0, sizeof(req));
    *(uint32_t *)(req + 0x00) = 0u;
    mta_strcopy((char *)(req + 0x04), ssid, 33);
    mta_strcopy((char *)(req + 0x25), psk, 65);
    *(uint32_t *)(req + 0x68) = FW_WIFI_START_CB;
    FW_WIFI_WORKER_START(req);
    return 1;
}

void m1_wifi_stop_ap(void) {
    int st = FW_WIFI_STATE();
    m1_wifi_uninstall_cpu2_p2p_hook();
    dev_log_begin("WIFI");
    dev_log_str("ap_stop cur_st="); dev_log_s32(st);
    dev_log_end(1);
    if (st != 0)
        FW_WIFI_STOP();
}

void m1_wifi_get_mac_str(char out[18]) {
    static const char HX[] = "0123456789abcdef";
    const volatile uint8_t *m = (const volatile uint8_t *)WIFI_MAC_ADDR;
    for (int i = 0; i < 6; i++) {
        uint8_t b = m[i];
        out[i * 3 + 0] = HX[b >> 4];
        out[i * 3 + 1] = HX[b & 15];
        out[i * 3 + 2] = (i < 5) ? ':' : '\0';
    }
}

int m1_wifi_get_ver(char *out, int cap) {
    if (!out || cap < 2) return -1;
    mta_memset(out, 0, (size_t)cap);
    int rc = FW_BCM_IOVAR("ver", out, (uint32_t)(cap - 1), 0u, 0u);
    out[cap - 1] = 0;
    for (int i = 0; i < cap && out[i]; i++) {
        if (out[i] == '\r' || out[i] == '\n') out[i] = ' ';
    }
    return rc;
}
