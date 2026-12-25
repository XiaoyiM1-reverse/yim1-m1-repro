#include "mta_wifi.h"
#include "mta_crypto.h"
#include "mta_dev.h"

#define VIEW             0x40000000u
#define MEM32(a)         (*(volatile uint32_t *)(a))
#define MEM8(a)          (*(volatile uint8_t *)(a))

#define WIFI_STATE_ADDR  0xC1434550u
#define WIFI_SSID_ADDR   0xC1434554u
#define WIFI_PSK_ADDR    0xC1434575u
#define WIFI_MAC_ADDR    0xC1557774u

/* CPU2 Broadcom BCM43430A1 image in CPU1 DRAM (copied to 0xDFC90000 by 0x42EB90) */
#define CPU2_HOOK_CPU1   0x0047FA08u  /* CPU2 0xDFCCEC08: bl #0xdfcd23e0 (closednet) */
#define CPU2_ORIG_WORD   0xEB000DF4u
#define CPU2_PATCH_WORD  0xEB02A021u  /* bl #0xdfd76c94 */
#define CPU2_CODE_CPU1   0x00527A94u  /* CPU2 0xDFD76C94 (292 B, ends at 0xDFD76DB7) */
#define CPU2_TMPL_CPU1   0x00527BC0u  /* CPU2 0xDFD76DC0 (32 B vndr_ie_setbuf_t) */
#define CPU2_STAT_CPU1   0x00527BE0u  /* CPU2 0xDFD76DE0 (32 B status + enable word) */
#define CPU2_STAT_ADDR   0x5FD76DE0u  /* CPU1 uncached view of CPU2 0xDFD76DE0 (addr - 0x80000000) */
#define CPU2_LIVE_HOOK   0x5FCCEC08u  /* CPU1 uncached view of live CPU2 0xDFCCEC08 */
#define CPU2_LIVE_CODE   0x5FD76C94u  /* CPU1 uncached view of live CPU2 0xDFD76C94 */
#define CPU2_LIVE_TMPL   0x5FD76DC0u  /* CPU1 uncached view of live CPU2 0xDFD76DC0 */
#define CPU2_LIVE_STAT   0x5FD76DE0u  /* CPU1 uncached view of live CPU2 0xDFD76DE0 */
#define CPU2_EN_CPU1     0x00527BFCu  /* CPU2 0xDFD76DFC (status word [7]: p2p_enable) */
#define CPU2_EN_ADDR     0x5FD76DFCu  /* CPU1 uncached view of CPU2 0xDFD76DFC */
#define CPU2_P2P_MAGIC   0x50325021u  /* "P2P!" */

extern void dcache_drop(uint32_t a, uint32_t b);

typedef int  (*fn_wifi_state_t)(void);
typedef void (*fn_wifi_start_t)(int);
typedef void (*fn_wifi_stop_t)(void);
typedef void (*fn_wifi_restore_t)(void);
typedef int  (*fn_bcm_iovar_t)(const char *name, void *data, uint32_t data_len, uint8_t is_set, uint8_t if_idx);

#define FW_WIFI_STATE    ((fn_wifi_state_t)0x00163A54u)
#define FW_WIFI_START    ((fn_wifi_start_t)0x00163858u)
#define FW_WIFI_STOP     ((fn_wifi_stop_t)0x001639ECu)
#define FW_WIFI_RESTORE  ((fn_wifi_restore_t)0x00163620u)
#define FW_BCM_IOVAR     ((fn_bcm_iovar_t)0x00435150u)

/* Capstone-verified gated ARM32 hook placed at CPU2 0xDFD76C94..0xDFD76DB7 (73 words):
 *   1. Calls original closednet(r0, r1, r2); aborts on non-zero return.
 *   2. Invalidates D-cache line 0xDFD76DE0, reads p2p_enable at [0xDFD76DFC];
 *      returns immediately unless == "P2P!" (0x50325021) so normal YI_M1_* SoftAP
 *      Beacons stay 100% stock Broadcom.
 *   3. Copies 32-byte vndr_ie_setbuf_t template from 0xDFD76DC0 to [sp+8..39].
 *   4. Queries cur_etheraddr via bcm_iovar(0xDFCD100C); copies 6-byte MAC to [sp+34..39].
 *   5. Calls bcm_bsscfg_iovar(0xDFCD1258, "vndr_ie", ..., is_set=1, if_idx=0, bss_idx=0),
 *      falling back to bcm_iovar(0xDFCD100C) if rc_bss != 0.
 *   6. Writes status [magic="P2P!", calls+1, rc_bss, rc_iov, rc_mac, mac[0..3], mac[4..5]]
 *      to 0xDFD76DE0, cleans D-cache line and executes DSB. */
static const uint32_t k_cpu2_p2p_hook[73] = {
    0xE92D47F0u, 0xE24DD030u, 0xEBFD6DCFu, 0xE1A04000u, 0xE3540000u, 0x1A00003Au,
    0xE59F00FCu, 0xE3A08000u, 0xEE070F36u, 0xEE078F9Au, 0xE590101Cu, 0xE59F20ECu,
    0xE1510002u, 0x1A000032u, 0xE59F00D0u, 0xE8B003EEu, 0xE28D0008u, 0xE88003EEu,
    0xE3A08000u, 0xE58D8000u, 0xE59F00BCu, 0xE28D1028u, 0xE3A02006u, 0xE1A03008u,
    0xEBFD68C4u, 0xE1A07000u, 0xE3570000u, 0x1A000006u, 0xE28D0028u, 0xE28D1022u,
    0xE3A02006u, 0xE4D03001u, 0xE4C13001u, 0xE2522001u, 0x1AFFFFFBu, 0xE59F9084u,
    0xE58D8000u, 0xE58D8004u, 0xE1A00009u, 0xE28D1008u, 0xE3A02020u, 0xE3A03001u,
    0xEBFD6945u, 0xE1A05000u, 0xE1A06005u, 0xE3550000u, 0x0A000006u, 0xE58D8000u,
    0xE1A00009u, 0xE28D1008u, 0xE3A02020u, 0xE3A03001u, 0xEBFD68A8u, 0xE1A06000u,
    0xE59F003Cu, 0xE59F103Cu, 0xE5902004u, 0xE2822001u, 0xE59D3028u, 0xE59D902Cu,
    0xE88000E6u, 0xE5803014u, 0xE5809018u, 0xEE070F3Au, 0xEE078F9Au, 0xE1A00004u,
    0xE28DD030u, 0xE8BD87F0u, 0xDFD76DC0u, 0xDFCDEE50u, 0xDFCDEEBCu, 0xDFD76DE0u,
    0x50325021u,
};

/* 32-byte vndr_ie_setbuf_t: "add\0", iecount=1, pktflag=0x03 (Beacon|ProbeResp),
 * P2P IE (0xDD len=18 OUI=50:6F:9A type=0x09), Capability (02 02 00 25 01),
 * Device ID (03 06 00 <6-byte MAC placeholder>). */
static const uint8_t k_p2p_ie_tmpl[32] = {
    'a', 'd', 'd', 0,
    1, 0, 0, 0,
    0x03, 0, 0, 0,
    0xDD, 18, 0x50, 0x6F, 0x9A, 0x09,
    0x02, 0x02, 0x00, 0x25, 0x01,
    0x03, 0x06, 0x00, 0, 0, 0, 0, 0, 0,
};

int m1_wifi_install_cpu2_p2p_hook(void) {
    int rc = 0;
    uint32_t w = MEM32(VIEW + CPU2_HOOK_CPU1);
    if (w == CPU2_ORIG_WORD) {
        for (uint32_t i = 0; i < 73u; i++)
            MEM32(VIEW + CPU2_CODE_CPU1 + i * 4u) = k_cpu2_p2p_hook[i];
        for (uint32_t i = 0; i < 32u; i++)
            MEM8(VIEW + CPU2_TMPL_CPU1 + i) = k_p2p_ie_tmpl[i];
        for (uint32_t i = 0; i < 8u; i++)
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
            for (uint32_t i = 0; i < 73u; i++)
                MEM32(CPU2_LIVE_CODE + i * 4u) = k_cpu2_p2p_hook[i];
            for (uint32_t i = 0; i < 32u; i++)
                MEM8(CPU2_LIVE_TMPL + i) = k_p2p_ie_tmpl[i];
            for (uint32_t i = 0; i < 8u; i++)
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
    for (uint32_t i = 0; i < 73u; i++)
        MEM32(VIEW + CPU2_CODE_CPU1 + i * 4u) = 0u;
    for (uint32_t i = 0; i < 32u; i++)
        MEM8(VIEW + CPU2_TMPL_CPU1 + i) = 0u;
    for (uint32_t i = 0; i < 8u; i++)
        MEM32(VIEW + CPU2_STAT_CPU1 + i * 4u) = 0u;

    dcache_drop(CPU2_HOOK_CPU1, CPU2_HOOK_CPU1 + 3u);
    dcache_drop(CPU2_CODE_CPU1, CPU2_CODE_CPU1 + (0x16Cu - 1u));

    if (MEM32(0xC0A02100u) != 0u) {
        if (MEM32(CPU2_LIVE_HOOK) == CPU2_PATCH_WORD)
            MEM32(CPU2_LIVE_HOOK) = CPU2_ORIG_WORD;
        for (uint32_t i = 0; i < 73u; i++)
            MEM32(CPU2_LIVE_CODE + i * 4u) = 0u;
        for (uint32_t i = 0; i < 32u; i++)
            MEM8(CPU2_LIVE_TMPL + i) = 0u;
        for (uint32_t i = 0; i < 8u; i++)
            MEM32(CPU2_LIVE_STAT + i * 4u) = 0u;
    }
}

void m1_wifi_get_cpu2_p2p_status(uint32_t out[7]) {
    if (!out) return;
    const volatile uint32_t *s = (const volatile uint32_t *)CPU2_STAT_ADDR;
    for (int i = 0; i < 7; i++) out[i] = s[i];
}

int m1_wifi_state(void) {
    return FW_WIFI_STATE();
}

int m1_wifi_start_ap(const char *ssid, const char *psk) {
    int st = FW_WIFI_STATE();
    int is_p2p = (ssid && mta_strncmp(ssid, "DIRECT-", 7) == 0) ? 1 : 0;
    dev_log_begin("WIFI");
    dev_log_str("ap_start ssid="); dev_log_sstr(ssid, 32u);
    dev_log_str(" cur_st="); dev_log_s32(st);
    dev_log_str(" p2p_en="); dev_log_s32(is_p2p);
    dev_log_end(1);
    if (st != 0) return 0;
    if (is_p2p) {
        m1_wifi_install_cpu2_p2p_hook();
        m1_wifi_set_p2p_enable(1);
    } else {
        m1_wifi_uninstall_cpu2_p2p_hook();
    }
    mta_strcopy((char *)WIFI_SSID_ADDR, ssid, 33);
    mta_strcopy((char *)WIFI_PSK_ADDR, psk, 65);
    FW_WIFI_START(0);
    FW_WIFI_RESTORE();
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

/* Inject 802.11 Wi-Fi Direct P2P Group Owner Vendor IE (0xDD, OUI 50:6F:9A, type 0x09)
 * into Beacon + Probe Response frames via BCM43430A1 WLC_SET_VAR "vndr_ie". */
int m1_wifi_inject_p2p_ie(void) {
    uint8_t buf[32];
    const volatile uint8_t *m = (const volatile uint8_t *)WIFI_MAC_ADDR;
    mta_memset(buf, 0, sizeof(buf));
    /* cmd = "add\0" */
    buf[0] = 'a'; buf[1] = 'd'; buf[2] = 'd'; buf[3] = 0;
    /* iecount = 1 (LE32) */
    buf[4] = 1;
    /* pktflag = 0x03 (VNDR_IE_BEACON_FLAG | VNDR_IE_PRBRSP_FLAG, LE32) */
    buf[8] = 0x03;
    /* vndr_ie_t: id=0xDD, len=18, OUI=50:6F:9A, type=0x09 (P2P IE) */
    buf[12] = 0xDD;
    buf[13] = 18;
    buf[14] = 0x50; buf[15] = 0x6F; buf[16] = 0x9A;
    buf[17] = 0x09;
    /* P2P Capability Attr: id=2, len=2, dev_cap=0x25, grp_cap=0x01 (Group Owner) */
    buf[18] = 0x02; buf[19] = 0x02; buf[20] = 0x00; buf[21] = 0x25; buf[22] = 0x01;
    /* P2P Device ID Attr: id=3, len=6, mac[0..5] */
    buf[23] = 0x03; buf[24] = 0x06; buf[25] = 0x00;
    for (int i = 0; i < 6; i++) buf[26 + i] = m[i];

    return FW_BCM_IOVAR("vndr_ie", buf, sizeof(buf), 1u, 0u);
}
