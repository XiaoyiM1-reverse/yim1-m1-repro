#include "mta_ble.h"
#include "mta_crypto.h"

/* BlueSDK addresses verified in listing/text.lst (3.2-cn) */
#define BT_MEC_BASE         0xC144F214u
#define BT_LE_HANDLERS      0xC145070Cu  /* ListEntry circular list of LE handlers */
#define BT_MELE_CMD_CB      0x001BF358u  /* mele.c command-complete callback (0x1E3B88) */
#define BT_INITED_ADDR      0xC1559DC0u
#define BT_CMD_PEND_ADDR    (BT_MEC_BASE + 0xC84u)
#define BT_HCI_STATUS_ADDR  (BT_MEC_BASE + 0x39u)

typedef void  (*fn_void_t)(void);
typedef void  (*fn_sleep_t)(uint32_t);
typedef int   (*fn_hci_cmd_t)(uint16_t opcode, uint8_t param_len);

typedef void  (*cmgr_cb_t)(void *handler, uint8_t ev, uint8_t status);
typedef int   (*fn_cmgr_reg_t)(void *h, cmgr_cb_t cb);
typedef int   (*fn_cmgr_dereg_t)(void *h);
typedef int   (*fn_cmgr_create_t)(void *h, const void *dev_addr);
typedef int   (*fn_cmgr_remove_t)(void *h);
typedef void *(*fn_cmgr_get_rem_t)(void *h);

typedef int   (*fn_gatt_init_t)(void *tok, void *rem_dev);
typedef int   (*fn_gatt_tok_t)(void *tok);
typedef int   (*fn_att_send_t)(void *ctx);

#define OS_LockStack            ((fn_void_t)0x001B07DCu)
#define OS_UnlockStack          ((fn_void_t)0x001B0860u)
#define OS_Sleep                ((fn_sleep_t)0x001B2474u)
#define MeSendHciCommand        ((fn_hci_cmd_t)0x001C0E38u)

#define CMGR_RegisterHandler    ((fn_cmgr_reg_t)0x001B3984u)
#define CMGR_DeregisterHandler  ((fn_cmgr_dereg_t)0x001B3AB4u)
#define CMGR_CreateDataLink     ((fn_cmgr_create_t)0x001B3B3Cu)
#define CMGR_RemoveDataLink     ((fn_cmgr_remove_t)0x001B3E18u)
#define CMGR_GetRemoteDevice    ((fn_cmgr_get_rem_t)0x001B3F88u)

#define GATT_CLIENT_InitToken   ((fn_gatt_init_t)0x001D79A8u)
#define GATT_CLIENT_Connect     ((fn_gatt_tok_t)0x001D79FCu)
#define GATT_CLIENT_Disconnect  ((fn_gatt_tok_t)0x001D7AC4u)
#define GATT_CLIENT_WriteChar   ((fn_gatt_tok_t)0x001D7CF4u)
#define GATT_SubmitRequest      ((fn_gatt_tok_t)0x001D6038u)
#define GATT_SendReadByGroup    ((fn_gatt_tok_t)0x001D6550u)
#define GATT_SendReadByType     ((fn_gatt_tok_t)0x001D65F0u)
#define ATT_SendPacket          ((fn_att_send_t)0x001D704Cu)

#define MEC_CMD_PARM(off)       (*(volatile uint8_t *)(BT_MEC_BASE + 0x15Fu + (off)))

struct bt_list_entry {
    uint32_t flink;
    uint32_t blink;
};

/* Exact BlueSDK BtHandlerEx layout verified at 0x1E5F70..0x1E5F8C */
struct bt_le_handler {
    struct bt_list_entry node;
    void *context;
    void (*callback)(void *ctx, const void *event);
    uint32_t mask;
};

/* All globals zero-initialized (.bss only — required by cc.py) */
static mta_ble_dev *g_scan_out;
static int g_scan_max;
static int g_scan_cnt;
static mta_raw_ev *g_raw_out;
static int g_raw_cnt;
static uint32_t g_hci_cb_seen;
static struct bt_le_handler g_le_handler;

/* GATT Client state (all zero-initialized in .bss) */
static uint8_t g_cmgr_h[0xC0];
static uint8_t g_gatt_tok[0x300];
static uint8_t g_att_rx[512];
static volatile uint32_t g_cmgr_ev_seen;
static volatile uint32_t g_cmgr_conn;
static volatile uint8_t  g_cmgr_st;
static volatile uint32_t g_gatt_conn;
static volatile uint32_t g_gatt_disc;
static volatile uint32_t g_gatt_ev_last;
static volatile uint32_t g_gatt_st_last;
static volatile uint32_t g_gatt_wr_done;
static volatile uint8_t  g_gatt_wr_err;
static volatile uint32_t g_att_done;
static volatile uint8_t  g_att_err;
static volatile uint16_t g_att_rx_len;

/* Small formatting helpers for logging */
static void fmt_u32(char **p, char *end, uint32_t v) {
    char tmp[12]; int n = 0;
    if (!v) { if (*p < end) *(*p)++ = '0'; return; }
    while (v) { tmp[n++] = (char)('0' + (v % 10u)); v /= 10u; }
    while (n > 0 && *p < end) *(*p)++ = tmp[--n];
}
static void fmt_hex(char **p, char *end, uint32_t v, int digits) {
    static const char HX[] = "0123456789ABCDEF";
    for (int i = digits - 1; i >= 0 && *p < end; i--)
        *(*p)++ = HX[(v >> (i * 4)) & 0xFu];
}
static void fmt_str(char **p, char *end, const char *s) {
    while (*s && *p < end) *(*p)++ = *s++;
}
static uint16_t rd_le16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}
static void wr_u16(uint8_t *base, uint32_t off, uint16_t v) {
    *(volatile uint16_t *)(base + off) = v;
}
static void wr_u32(uint8_t *base, uint32_t off, uint32_t v) {
    *(volatile uint32_t *)(base + off) = v;
}
static uint16_t rd_u16(const uint8_t *base, uint32_t off) {
    return *(const volatile uint16_t *)(base + off);
}
static uint32_t rd_u32(const uint8_t *base, uint32_t off) {
    return *(const volatile uint32_t *)(base + off);
}

static void log_kv_hex(mta_ble_log_fn log_fn, const char *k1, uint32_t v1, int d1,
                       const char *k2, uint32_t v2, int d2) {
    if (!log_fn) return;
    char buf[96], *p = buf, *end = buf + sizeof(buf) - 1;
    fmt_str(&p, end, k1); fmt_hex(&p, end, v1, d1);
    if (k2) { fmt_str(&p, end, k2); fmt_hex(&p, end, v2, d2); }
    *p = 0;
    log_fn(buf);
}

static void check_uuid16(mta_ble_dev *d, uint16_t u) {
    if (u == MTA_ADV_UUID_V1 || u == MTA_ADV_UUID_LEGACY) {
        d->is_mta = 1;
        if (!d->mta_ver) d->mta_ver = 1;
    } else if (u == MTA_ADV_UUID_V2_A || u == MTA_ADV_UUID_V2_B) {
        d->is_mta = 1;
        if (!d->mta_ver) d->mta_ver = 2;
    }
}

static void copy_trimmed_name(char dst[32], const uint8_t *src, int len) {
    int n = 0;
    for (int i = 0; i < len && n < 31; i++) {
        uint8_t c = src[i];
        if (c == 0 || c == '\t') break;
        dst[n++] = (char)c;
    }
    while (n > 0 && dst[n - 1] == ' ') n--;
    dst[n] = 0;
}

static void set_sender_id(char out[8], uint8_t hi, uint8_t lo) {
    static const char HX[] = "0123456789abcdef";
    out[0] = HX[hi >> 4];
    out[1] = HX[hi & 15];
    out[2] = HX[lo >> 4];
    out[3] = HX[lo & 15];
    out[4] = 0;
}

/* Parse BLE AD structures for MTA v1 (0x3331/0xFFFF), v2 (0x3333/0x3334),
 * Xiaomi HyperOS (0xFDAA / 0x038F), 128-bit UUIDs, and Name */
static void parse_ad_data(mta_ble_dev *d, const uint8_t *ad, int len) {
    int i = 0;
    while (i < len) {
        int flen = ad[i++];
        if (flen == 0 || i + flen > len) break;
        uint8_t ftype = ad[i];
        const uint8_t *val = ad + i + 1;
        int vlen = flen - 1;
        if (ftype == 0x02 || ftype == 0x03) {
            for (int k = 0; k + 1 < vlen; k += 2) {
                uint16_t u = (uint16_t)(val[k] | (val[k + 1] << 8));
                check_uuid16(d, u);
            }
        } else if (ftype == 0x06 || ftype == 0x07) {
            for (int k = 0; k + 15 < vlen; k += 16) {
                uint16_t u = (uint16_t)(val[k + 12] | (val[k + 13] << 8));
                check_uuid16(d, u);
            }
        } else if (ftype == 0x16 && vlen >= 2) {
            uint16_t u = (uint16_t)(val[0] | (val[1] << 8));
            if (u == 0x0204u && vlen > 10) {
                /* OnePlus / OPPO Scan Response Service Data UUID 0x0204 (e.g. "uxrokuchyan") */
                d->is_mta = 1;
                if (!d->mta_ver) d->mta_ver = 1;
                if (d->name[0] == 0) copy_trimmed_name(d->name, val + 10, vlen - 10);
            } else if (u != MTA_ADV_UUID_XIAOMI) {
                check_uuid16(d, u);
                if (vlen == 6 || vlen == 8) {
                    /* Brand frame: 2B UUID (lo=brand_id, hi=flags 0x00..0x1F) + 6B prefix.
                     * Covers OPPO(10..19), vivo(20..29), Xiaomi(30..39), OnePlus(41..45),
                     * Meizu(50..59), Nubia(60..69), Samsung(70..75), ZTE(80..89), Honor(140..149 = 0x8C..0x95). */
                    if ((val[1] & 0xE0u) == 0u) {
                        uint8_t bid = val[0];
                        if ((bid >= 10 && bid <= 19) || (bid >= 20 && bid <= 29) ||
                            (bid >= 30 && bid <= 39) || (bid >= 41 && bid <= 45) ||
                            (bid >= 50 && bid <= 59) || (bid >= 60 && bid <= 69) ||
                            (bid >= 70 && bid <= 75) || (bid >= 80 && bid <= 89) ||
                            (bid >= 140 && bid <= 149)) {
                            d->brand_id = bid;
                        }
                    }
                }
                if (vlen >= 27 &&
                    (u == MTA_ADV_UUID_V1 || u == MTA_ADV_UUID_LEGACY ||
                     u == 0x0000u || u == 0x0100u || vlen == 29)) {
                    /* Standard MTA v1 Scan Response (27B payload: [0..9] id/prefix, [10..24] UTF-8 name, [26] flags):
                     * Honor MagicOS uses UUID 0x0000, Meizu uses 0x0100, CatShare/Xiaomi use 0xFFFF. */
                    if (!d->sender_id[0]) set_sender_id(d->sender_id, val[10], val[11]);
                    if (d->name[0] == 0) copy_trimmed_name(d->name, val + 12, vlen - 13);
                }
            }
        } else if ((ftype == 0x08 || ftype == 0x09) && vlen > 0) {
            copy_trimmed_name(d->name, val, vlen);
        }
        i += flen;
    }
}

/* Exact BlueSDK callback signature: callback(ctx=r0, event=r1)
 * Exact MeLeEvent (0x4C bytes) LE Advertising Report (0x00000E07) offsets from 0x1E5964..0x1E59B8:
 *   +0x00 event type (0x00000E07)
 *   +0x10 bdAddr[6]
 *   +0x18 addrType (u8)
 *   +0x28 advType (u8)
 *   +0x29 adLen (u8, <= 31)
 *   +0x2A adData[31]
 *   +0x49 rssi (s8) */
static void on_le_event(void *ctx, const void *ev) {
    (void)ctx;
    uint32_t seq = g_hci_cb_seen++;
    if (!ev) return;
    const uint8_t *e = (const uint8_t *)ev;
    uint32_t etype = *(const uint32_t *)e;

    if (g_raw_out && g_raw_cnt < MTA_RAW_EV_MAX) {
        mta_raw_ev *s = &g_raw_out[g_raw_cnt++];
        s->seq = seq;
        s->etype = etype;
        mta_memcpy(s->bytes, e, 76);
    }

    if (!g_scan_out) return;
    if (etype == 0x00000E07u) {
        const uint8_t *addr = e + 0x10;
        uint8_t addr_type = e[0x18];
        uint8_t adv_type = e[0x28];
        uint8_t dlen = e[0x29];
        int8_t rssi = (int8_t)e[0x49];
        if (dlen > 31) dlen = 31;

        int found = -1;
        for (int i = 0; i < g_scan_cnt; i++) {
            if (mta_memcmp(g_scan_out[i].addr, addr, 6) == 0) { found = i; break; }
        }
        if (found >= 0) {
            g_scan_out[found].rssi = rssi;
            if (adv_type != 4u) g_scan_out[found].adv_type = adv_type;
            parse_ad_data(&g_scan_out[found], e + 0x2A, dlen);
        } else {
            mta_ble_dev probe;
            mta_memset(&probe, 0, sizeof(probe));
            parse_ad_data(&probe, e + 0x2A, dlen);
            if (g_scan_cnt < g_scan_max) {
                found = g_scan_cnt++;
            } else if (probe.is_mta) {
                /* Evict worst non-MTA slot: prefer unnamed lowest RSSI, then named lowest RSSI */
                int best = -1, best_named = 1;
                int8_t best_rssi = 127;
                for (int i = 0; i < g_scan_cnt; i++) {
                    if (g_scan_out[i].is_mta) continue;
                    int named = (g_scan_out[i].name[0] != 0);
                    if (best < 0 || (named < best_named) ||
                        (named == best_named && g_scan_out[i].rssi < best_rssi)) {
                        best = i;
                        best_named = named;
                        best_rssi = g_scan_out[i].rssi;
                    }
                }
                found = best;
            } else if (probe.name[0] != 0) {
                /* Evict worst unnamed non-MTA slot so named devices stay visible */
                int best = -1;
                int8_t best_rssi = 127;
                for (int i = 0; i < g_scan_cnt; i++) {
                    if (g_scan_out[i].is_mta || g_scan_out[i].name[0] != 0) continue;
                    if (best < 0 || g_scan_out[i].rssi < best_rssi) {
                        best = i;
                        best_rssi = g_scan_out[i].rssi;
                    }
                }
                found = best;
            }
            if (found >= 0) {
                mta_memcpy(probe.addr, addr, 6);
                probe.addr_type = addr_type;
                probe.adv_type = adv_type;
                probe.rssi = rssi;
                g_scan_out[found] = probe;
            }
        }
    }
}

static int ptr_valid(uint32_t p) {
    return (p >= 0x40000000u && (p & 3u) == 0u);
}

static void le_list_remove(struct bt_list_entry *e);

static void le_list_insert_head(struct bt_list_entry *head, struct bt_list_entry *e) {
    if (!head || !e) return;
    if (e->flink != 0u || e->blink != 0u)
        le_list_remove(e);
    uint32_t first = head->flink;
    if (!ptr_valid(first)) {
        head->flink = (uint32_t)head;
        head->blink = (uint32_t)head;
        first = (uint32_t)head;
    }
    e->flink = first;
    e->blink = (uint32_t)head;
    ((struct bt_list_entry *)first)->blink = (uint32_t)e;
    head->flink = (uint32_t)e;
}

static uint8_t g_hci_parms[16];

static int safe_me_hci(uint16_t opcode, const uint8_t *parms, uint8_t plen) {
    /* Exact async BlueSDK HCI path used by author's ADRP (0x056111C0..0x05611308) */
    volatile uint32_t *const tok = (volatile uint32_t *)0xC1559754u;
    volatile uint32_t *const flag = (volatile uint32_t *)(0xC1559754u - 0x340u);
    volatile uint32_t *const stw = (volatile uint32_t *)(0xC1559754u - 0x31Cu);

    uint32_t waited = 0u;
    while ((*flag & 0x10000u) != 0u && waited < 600u) {
        OS_Sleep(20);
        waited += 20u;
    }
    OS_LockStack();
    if ((*flag & 0x10000u) != 0u ||
        *(volatile uint32_t *)0xC1559DC0u != 1u ||
        *(volatile uint32_t *)0xC1559F28u == 0u ||
        *(volatile uint16_t *)0xC1559F24u != 0u) {
        OS_UnlockStack();
        return -31;
    }
    if (plen > 16u) plen = 16u;
    for (uint8_t i = 0; i < plen; i++)
        g_hci_parms[i] = parms[i];
    for (int i = 0; i < 17; i++)
        tok[i] = 0u;
    tok[0x1Cu / 4u] = 0x0019D39Cu;
    tok[0x20u / 4u] = (uint32_t)opcode | ((uint32_t)plen << 16);
    tok[0x24u / 4u] = (uint32_t)g_hci_parms;
    tok[0x28u / 4u] = 0x0Eu;
    int rc = ((int (*)(void *))0x001C91B0u)((void *)tok);
    if (rc == 2) {
        *flag |= 0x10000u;
        OS_UnlockStack();
        waited = 0u;
        while ((*flag & 0x10000u) != 0u && waited < 1000u) {
            OS_Sleep(10);
            waited += 10u;
        }
        if ((*flag & 0x10000u) != 0u) return -31;
        uint32_t sv = *stw;
        if (sv == 0u) return 0;
        return (int)((sv >> 16) & 0xFFu);
    }
    OS_UnlockStack();
    return -31;
}

static void le_list_remove(struct bt_list_entry *e) {
    if (!e) return;
    uint32_t next = e->flink;
    uint32_t prev = e->blink;
    if (ptr_valid(prev) && ptr_valid(next)) {
        ((struct bt_list_entry *)prev)->flink = next;
        ((struct bt_list_entry *)next)->blink = prev;
    }
    e->flink = 0;
    e->blink = 0;
}

int m1_ble_scan(mta_ble_dev *out, int max_devs, uint32_t duration_ms,
                volatile uint32_t *stop_flag,
                mta_raw_ev *raw_out, mta_scan_diag *diag,
                mta_ble_log_fn log_fn) {
    g_scan_out = out;
    g_scan_max = (max_devs > MTA_BLE_MAX_DEVS) ? MTA_BLE_MAX_DEVS : max_devs;
    g_scan_cnt = 0;
    g_raw_out = raw_out;
    g_raw_cnt = 0;
    g_hci_cb_seen = 0;
    mta_memset(out, 0, sizeof(mta_ble_dev) * (size_t)g_scan_max);
    if (diag) mta_memset(diag, 0, sizeof(*diag));

    if (diag) {
        diag->bt_inited = *(volatile uint32_t *)BT_INITED_ADDR;
        diag->cmd_pend_pre = *(volatile uint32_t *)BT_CMD_PEND_ADDR;
    }

    /* Readiness check matching ADRP 0x05610E78 before touching BlueSDK lists or HCI */
    int ready = 0;
    uint32_t rflags = 0u;
    for (int w = 0; w < 30; w++) {
        if (stop_flag && *stop_flag) return -2;
        int bt_inited = (*(volatile uint32_t *)0xC1559DC0u == 1u);
        int f24_ptr = (*(volatile uint32_t *)0xC1559F28u != 0u);
        int f24_busy = (*(volatile uint16_t *)0xC1559F24u == 0u);
        int h7788_flags = ((*(volatile uint16_t *)0xC145778Cu & 0x0FEFu) == 0u);
        int bt_rdy = (*(volatile uint32_t *)0xC1559EB4u != 0u || *(volatile uint8_t *)0xC1457788u != 0u);
        int cmd_idle = ((*(volatile uint32_t *)(0xC1559754u - 0x340u) & 0x10000u) == 0u);
        int adrp_idle = 1;
#ifdef EXT32PLUS
        if (*(volatile uint32_t *)0x416D6D64u != 0u) {
            adrp_idle = (*(volatile uint32_t *)0x4567A2BCu == 0u &&
                         *(volatile uint32_t *)0x4567B96Cu == 0u &&
                         *(volatile uint32_t *)0x4567B6C4u == 0u);
        }
#endif
        rflags = (uint32_t)(bt_inited | (f24_ptr << 1) | (f24_busy << 2) |
                            (h7788_flags << 3) | (bt_rdy << 4) |
                            (cmd_idle << 5) | (adrp_idle << 6));
        if (rflags == 0x7Fu) { ready = 1; break; }
        OS_Sleep(50);
    }
    if (!ready) {
        log_kv_hex(log_fn, "BLE scan: not ready flags=0x", rflags, 2, NULL, 0, 0);
        return -30;
    }

    if (log_fn) log_fn("BLE scan: register BtHandlerEx on 0xC145070C");
    g_le_handler.context = 0;
    g_le_handler.callback = on_le_event;
    g_le_handler.mask = 0xFFFFFFFFu;

    OS_LockStack();
    le_list_insert_head((struct bt_list_entry *)BT_LE_HANDLERS, &g_le_handler.node);
    OS_UnlockStack();

    /* 0. Ensure any prior scan is disabled (avoids Command Disallowed 0x0C) */
    static const uint8_t p_dis[2] = {0x00, 0x00};
    int r0 = safe_me_hci(0x200Cu, p_dis, 2);
    if (r0 == -31) {
        OS_LockStack(); le_list_remove(&g_le_handler.node); OS_UnlockStack();
        if (log_fn) log_fn("BLE scan: abort r0=-31 (cmdPending/BT not ready)");
        return -31;
    }
    OS_Sleep(100);

    /* 1. HCI LE Set Scan Parameters (0x200B, 7 bytes): active=1, interval=0x0030 (30ms), window=0x002E (28.75ms, 96% duty) */
    static const uint8_t p_param[7] = {0x01, 0x30, 0x00, 0x2E, 0x00, 0x00, 0x00};
    int r1 = safe_me_hci(0x200Bu, p_param, 7);
    if (r1 == -31) {
        OS_LockStack(); le_list_remove(&g_le_handler.node); OS_UnlockStack();
        if (log_fn) log_fn("BLE scan: abort r1=-31 (cmdPending/BT not ready)");
        return -31;
    }
    OS_Sleep(150);
    uint8_t st1 = *(volatile uint8_t *)BT_HCI_STATUS_ADDR;

    /* 2. HCI LE Set Scan Enable (0x200C, 2 bytes): enable=1, filter_dup=0 */
    static const uint8_t p_en[2] = {0x01, 0x00};
    int r2 = safe_me_hci(0x200Cu, p_en, 2);
    if (r2 == -31) {
        OS_LockStack(); le_list_remove(&g_le_handler.node); OS_UnlockStack();
        if (log_fn) log_fn("BLE scan: abort r2=-31 (cmdPending/BT not ready)");
        return -31;
    }
    OS_Sleep(150);
    uint8_t st2 = *(volatile uint8_t *)BT_HCI_STATUS_ADDR;

    if (diag) {
        diag->r0_dis = r0;
        diag->r1_param = r1;
        diag->st1_param = st1;
        diag->r2_en = r2;
        diag->st2_en = st2;
    }

    uint32_t steps = duration_ms / 100u;
    if (!steps) steps = 1;
    for (uint32_t i = 0; i < steps; i++) {
        if (stop_flag && *stop_flag) break;
        OS_Sleep(100);
    }

    /* 3. Disable LE scan */
    OS_Sleep(150);
    (void)safe_me_hci(0x200Cu, p_dis, 2);
    OS_LockStack();
    le_list_remove(&g_le_handler.node);
    OS_UnlockStack();

    if (diag) {
        diag->cb_total = g_hci_cb_seen;
        diag->raw_saved = g_raw_cnt;
    }

    /* Sort by (is_mta desc, named desc, rssi desc) so closest named MTA phone is DEV#0 */
    for (int i = 0; i < g_scan_cnt; i++) {
        for (int j = i + 1; j < g_scan_cnt; j++) {
            int swap = 0;
            int ni = (out[i].name[0] != 0);
            int nj = (out[j].name[0] != 0);
            if (out[j].is_mta > out[i].is_mta) swap = 1;
            else if (out[j].is_mta == out[i].is_mta && nj > ni) swap = 1;
            else if (out[j].is_mta == out[i].is_mta && nj == ni && out[j].rssi > out[i].rssi) swap = 1;
            if (swap) {
                mta_ble_dev tmp = out[i]; out[i] = out[j]; out[j] = tmp;
            }
        }
    }
    g_scan_out = NULL;
    g_raw_out = NULL;
    return g_scan_cnt;
}

/* ----------------------------------------------------- BlueSDK GATT Client */
static void on_cmgr_ev(void *h, uint8_t ev, uint8_t st) {
    (void)h;
    g_cmgr_ev_seen = ev;
    g_cmgr_st = st;
    if (ev == 1 && st == 0) g_cmgr_conn = 1;      /* CMEVENT_DATA_LINK_CON_CNF */
    else if (ev == 3) g_cmgr_conn = 0;             /* CMEVENT_DATA_LINK_DIS */
}

static void on_gatt_ev(void *tok, uint32_t *ev) {
    (void)tok;
    if (!ev) return;
    uint32_t code = ev[0];
    uint32_t st = ev[1];
    g_gatt_ev_last = code;
    g_gatt_st_last = st;
    if (code == 0x0F00u && st == 0) g_gatt_conn = 1;
    else if (code == 0x0F01u) { g_gatt_conn = 0; g_gatt_disc = 1; }
    else if (code == 0x0F0Eu) { g_gatt_wr_err = (uint8_t)st; g_gatt_wr_done = 1; }
}

static int recv_simple(void *tok) {
    uint8_t *t = (uint8_t *)tok;
    uint16_t n = rd_u16(t, 0x268u);
    if (n > sizeof(g_att_rx)) n = (uint16_t)sizeof(g_att_rx);
    if (n > 0) mta_memcpy(g_att_rx, t + 0x64u, n);
    g_att_rx_len = n;
    g_att_err = 0;
    g_att_done = 1;
    return 0; /* BT_STATUS_SUCCESS */
}

static int err_simple(void *tok) {
    uint8_t *t = (uint8_t *)tok;
    g_att_err = *(const volatile uint8_t *)(t + 0x28u);
    g_att_rx_len = 0;
    g_att_done = 1;
    return 1; /* BT_STATUS_FAILED */
}

/* Custom ATT Exchange MTU sender (requests 512 so 242B P2pInfo uses single ATT_WRITE_REQ) */
static int send_att_mtu(void *tok) {
    uint8_t *t = (uint8_t *)tok;
    uint8_t *ctx = (uint8_t *)rd_u32(t, 0x54u);
    if (!ctx) return 1;
    *(volatile uint8_t *)(ctx + 0x1F4u) = 0x02u; /* ATT_EXCHANGE_MTU_REQ */
    wr_u16(ctx, 0x1FCu, 512u);
    *(volatile uint8_t *)(ctx + 0x194u) = 0x03u; /* ATT_EXCHANGE_MTU_RSP */
    return ATT_SendPacket(ctx);
}

/* Custom ATT Read / Read Blob sender matching BlueSDK ATT_SendPacket layout */
static int send_att_read(void *tok) {
    uint8_t *t = (uint8_t *)tok;
    uint8_t *ctx = (uint8_t *)rd_u32(t, 0x54u);
    if (!ctx) return 1;
    uint16_t handle = rd_u16(t, 0x10u);
    uint16_t offset = rd_u16(t, 0x14u);
    if (offset == 0) {
        *(volatile uint8_t  *)(ctx + 0x1F4u) = 0x0Au; /* ATT_READ_REQ */
        wr_u16(ctx, 0x1FCu, handle);
        *(volatile uint8_t  *)(ctx + 0x194u) = 0x0Bu; /* ATT_READ_RSP */
    } else {
        *(volatile uint8_t  *)(ctx + 0x1F4u) = 0x0Cu; /* ATT_READ_BLOB_REQ */
        wr_u16(ctx, 0x1FCu, handle);
        wr_u16(ctx, 0x1FEu, offset);
        *(volatile uint8_t  *)(ctx + 0x194u) = 0x0Du; /* ATT_READ_BLOB_RSP */
    }
    return ATT_SendPacket(ctx);
}

static int submit_and_wait(uint32_t op_ev, fn_gatt_tok_t send_fn,
                           uint32_t timeout_ms, volatile uint32_t *stop_flag) {
    g_att_done = 0;
    g_att_err = 0;
    g_att_rx_len = 0;

    OS_LockStack();
    wr_u32(g_gatt_tok, 0x270u, op_ev);
    wr_u32(g_gatt_tok, 0x274u, (uint32_t)send_fn);
    wr_u32(g_gatt_tok, 0x278u, (uint32_t)recv_simple);
    wr_u32(g_gatt_tok, 0x27Cu, (uint32_t)err_simple);
    int rc = GATT_SubmitRequest(g_gatt_tok);
    OS_UnlockStack();

    if (rc != 2 && rc != 0) return -1;
    uint32_t waited = 0;
    while (!g_att_done && waited < timeout_ms) {
        if (stop_flag && *stop_flag) return -2;
        OS_Sleep(20);
        waited += 20;
    }
    if (!g_att_done) return -3;
    return g_att_err ? -(int)g_att_err : 0;
}

int m1_ble_handshake(const mta_ble_dev *target,
                     mta_rng_ctx *rng,
                     const char *id_hex,
                     const char *ssid,
                     const char *psk,
                     const char *mac,
                     uint16_t port,
                     uint32_t freq_mhz,
                     const char *dev_name,
                     uint32_t file_count,
                     mta_device_info *peer_info,
                     volatile uint32_t *stop_flag,
                     mta_ble_log_fn log_fn) {
    int ret = -1;
    int cmgr_reg = 0, cmgr_link = 0, gatt_up = 0;

    mta_memset(g_cmgr_h, 0, sizeof(g_cmgr_h));
    mta_memset(g_gatt_tok, 0, sizeof(g_gatt_tok));
    mta_memset(g_att_rx, 0, sizeof(g_att_rx));
    g_cmgr_ev_seen = 0; g_cmgr_conn = 0; g_cmgr_st = 0;
    g_gatt_conn = 0; g_gatt_disc = 0; g_gatt_ev_last = 0; g_gatt_st_last = 0;
    g_gatt_wr_done = 0; g_gatt_wr_err = 0;
    g_att_done = 0; g_att_err = 0; g_att_rx_len = 0;

    /* 1. Build 12-byte BtDevAddr */
    uint8_t dev_addr[12];
    mta_memset(dev_addr, 0, sizeof(dev_addr));
    mta_memcpy(dev_addr, target->addr, 6);
    dev_addr[8] = (target->addr_type == 1) ? 1u : 0u;

    if (log_fn) log_fn("GATT: CMGR_RegisterHandler + CreateDataLink");
    int rc = CMGR_RegisterHandler(g_cmgr_h, on_cmgr_ev);
    if (rc != 0) {
        log_kv_hex(log_fn, "GATT: CMGR_Reg fail rc=0x", (uint32_t)rc, 2, NULL, 0, 0);
        return -10;
    }
    cmgr_reg = 1;

    rc = CMGR_CreateDataLink(g_cmgr_h, dev_addr);
    log_kv_hex(log_fn, "GATT: CreateDataLink rc=0x", (uint32_t)rc, 2, " addr_t=", dev_addr[8], 1);
    if (rc != 0 && rc != 2) { ret = -11; goto cleanup; }
    cmgr_link = 1;

    uint32_t waited = 0;
    while (!g_cmgr_conn && waited < 5000u) {
        if (stop_flag && *stop_flag) { ret = -2; goto cleanup; }
        OS_Sleep(20);
        waited += 20;
    }
    if (!g_cmgr_conn) {
        log_kv_hex(log_fn, "GATT: CMGR timeout ev=0x", g_cmgr_ev_seen, 2, " st=0x", g_cmgr_st, 2);
        ret = -12;
        goto cleanup;
    }
    if (log_fn) log_fn("GATT: CMGR LE link UP!");
    OS_Sleep(100); /* allow shared 2.4 GHz radio to settle before GATT connect */

    /* 2. Init & Connect GATT Client */
    void *rem_dev = CMGR_GetRemoteDevice(g_cmgr_h);
    if (!rem_dev) {
        if (log_fn) log_fn("GATT: CMGR_GetRemoteDevice returned NULL");
        ret = -13;
        goto cleanup;
    }
    wr_u32(g_gatt_tok, 0x08u, 0);
    wr_u32(g_gatt_tok, 0x0Cu, (uint32_t)on_gatt_ev);
    rc = GATT_CLIENT_InitToken(g_gatt_tok, rem_dev);
    if (rc != 0) {
        log_kv_hex(log_fn, "GATT: InitToken fail rc=0x", (uint32_t)rc, 2, NULL, 0, 0);
        ret = -14;
        goto cleanup;
    }
    rc = GATT_CLIENT_Connect(g_gatt_tok);
    log_kv_hex(log_fn, "GATT: Connect rc=0x", (uint32_t)rc, 2, NULL, 0, 0);
    if (rc == 0) g_gatt_conn = 1;
    else if (rc != 2) { ret = -15; goto cleanup; }
    gatt_up = 1;

    waited = 0;
    while (!g_gatt_conn && !g_gatt_disc && waited < 3000u) {
        if (stop_flag && *stop_flag) { ret = -2; goto cleanup; }
        OS_Sleep(20);
        waited += 20;
    }
    if (!g_gatt_conn) {
        log_kv_hex(log_fn, "GATT: Connect fail last_ev=0x", g_gatt_ev_last, 4, " st=0x", g_gatt_st_last, 2);
        ret = -16;
        goto cleanup;
    }

    /* 2b. Negotiate ATT MTU=512 so 242-byte P2pInfo goes in a single ATT_WRITE_REQ (0x12) */
    uint16_t mtu = 23u;
    (void)submit_and_wait(0x0F02u, send_att_mtu, 2000u, stop_flag);
    {
        uint8_t *att_ctx = (uint8_t *)rd_u32(g_gatt_tok, 0x54u);
        if (att_ctx) {
            uint16_t nm = rd_u16(att_ctx, 0x1Cu);
            if (nm >= 23u) mtu = nm;
        }
        char mbuf[48], *mp = mbuf, *mend = mbuf + sizeof(mbuf) - 1;
        fmt_str(&mp, mend, "GATT: negotiated MTU=");
        fmt_u32(&mp, mend, mtu);
        *mp = 0;
        if (log_fn) log_fn(mbuf);
    }
    if (log_fn) log_fn("GATT: connected, discovering service 0x9955...");

    /* 3. Discover Primary Service 0x9955 */
    uint16_t svc_start = 0, svc_end = 0;
    uint32_t cur = 1;
    while (cur <= 0xFFFFu && !svc_start) {
        wr_u16(g_gatt_tok, 0x280u, (uint16_t)cur);
        int sr = submit_and_wait(0x0F03u, GATT_SendReadByGroup, 3000u, stop_flag);
        if (sr != 0 || g_att_rx_len == 0) break;
        uint8_t elen = *(const volatile uint8_t *)(g_gatt_tok + 0x282u);
        if (elen < 6) break;
        uint16_t last_eh = 0;
        for (uint16_t pos = 0; pos + elen <= g_att_rx_len; pos = (uint16_t)(pos + elen)) {
            const uint8_t *p = g_att_rx + pos;
            uint16_t sh = rd_le16(p);
            uint16_t eh = rd_le16(p + 2);
            uint16_t u16 = (elen == 6) ? rd_le16(p + 4) : (elen == 20 ? rd_le16(p + 16) : 0);
            last_eh = eh;
            if (u16 == MTA_GATT_SVC_UUID) {
                svc_start = sh; svc_end = eh;
                break;
            }
        }
        if (last_eh == 0 || last_eh == 0xFFFFu) break;
        cur = (uint32_t)last_eh + 1u;
    }
    if (!svc_start) {
        log_kv_hex(log_fn, "GATT: svc 0x9955 not found err=0x", g_att_err, 2, " rx=", g_att_rx_len, 2);
        ret = -17;
        goto cleanup;
    }
    log_kv_hex(log_fn, "GATT: found 0x9955 start=0x", svc_start, 4, " end=0x", svc_end, 4);

    /* 4. Discover Characteristics 0x9954 (STATUS) & 0x9953 (P2P) */
    uint16_t hdl_status = 0, hdl_p2p = 0;
    cur = svc_start;
    while (cur <= svc_end && (!hdl_status || !hdl_p2p)) {
        wr_u16(g_gatt_tok, 0x280u, (uint16_t)cur);
        wr_u16(g_gatt_tok, 0x282u, svc_end);
        *(volatile uint8_t *)(g_gatt_tok + 0x284u) = 2u;
        wr_u16(g_gatt_tok, 0x288u, 0x2803u); /* Characteristic Declaration */
        int sr = submit_and_wait(0x0F06u, GATT_SendReadByType, 3000u, stop_flag);
        if (sr != 0 || g_att_rx_len == 0) break;
        uint8_t elen = *(const volatile uint8_t *)(g_gatt_tok + 0x298u);
        if (elen < 7) break;
        uint16_t last_dh = 0;
        for (uint16_t pos = 0; pos + elen <= g_att_rx_len; pos = (uint16_t)(pos + elen)) {
            const uint8_t *p = g_att_rx + pos;
            uint16_t decl_h = rd_le16(p);
            uint16_t val_h = rd_le16(p + 3);
            uint16_t u16 = (elen == 7) ? rd_le16(p + 5) : (elen == 21 ? rd_le16(p + 17) : 0);
            last_dh = decl_h;
            if (u16 == MTA_GATT_CHAR_STATUS) hdl_status = val_h;
            else if (u16 == MTA_GATT_CHAR_P2P) hdl_p2p = val_h;
        }
        if (last_dh == 0 || last_dh >= svc_end) break;
        cur = (uint32_t)last_dh + 1u;
    }
    log_kv_hex(log_fn, "GATT: h9954=0x", hdl_status, 4, " h9953=0x", hdl_p2p, 4);
    if (!hdl_status || !hdl_p2p) { ret = -18; goto cleanup; }

    /* 5. Read CHAR_STATUS (0x9954) with Read + Read Blob loop */
    char status_json[512];
    mta_memset(status_json, 0, sizeof(status_json));
    uint16_t off = 0;
    while (off + 1 < sizeof(status_json)) {
        wr_u16(g_gatt_tok, 0x10u, hdl_status);
        wr_u16(g_gatt_tok, 0x14u, off);
        int sr = submit_and_wait(0x0F09u, send_att_read, 3000u, stop_flag);
        if (sr != 0 || g_att_rx_len == 0) break;
        uint16_t copy = g_att_rx_len;
        if (off + copy >= sizeof(status_json)) copy = (uint16_t)(sizeof(status_json) - 1 - off);
        mta_memcpy(status_json + off, g_att_rx, copy);
        off = (uint16_t)(off + copy);
        if (g_att_rx_len + 1u < mtu) break;
    }
    status_json[off] = 0;
    if (log_fn) {
        /* Log FULL STATUS JSON in 100-byte chunks so trailing OEM fields after "key" are never truncated */
        uint16_t pos = 0;
        uint32_t ci = 0;
        while (pos < off && ci < 5u) {
            char snippet[120];
            uint16_t take = (uint16_t)((off - pos < 100u) ? (off - pos) : 100u);
            snippet[0] = 'S'; snippet[1] = 'T'; snippet[2] = 'A'; snippet[3] = 'T';
            snippet[4] = '['; snippet[5] = (char)('0' + ci); snippet[6] = ']'; snippet[7] = ':'; snippet[8] = ' ';
            mta_memcpy(snippet + 9, status_json + pos, take);
            snippet[9 + take] = 0;
            log_fn(snippet);
            pos = (uint16_t)(pos + take);
            ci++;
        }
    }
    if (off == 0 || mta_parse_device_info(status_json, off, peer_info) != 0) {
        if (log_fn) log_fn("GATT: parse DeviceInfo failed");
        ret = -19;
        goto cleanup;
    }

    /* 6. Build encrypted P2pInfo & Write CHAR_P2P (0x9953) */
    char p2p_json[512];
    int pn = mta_build_p2p_info(rng, peer_info, id_hex, ssid, psk, mac, port,
                                freq_mhz, dev_name, file_count,
                                p2p_json, sizeof(p2p_json));
    if (pn <= 0) {
        if (log_fn) log_fn("GATT: mta_build_p2p_info failed");
        ret = -20;
        goto cleanup;
    }
    {
        char msg[64], *p = msg, *end = msg + sizeof(msg) - 1;
        fmt_str(&p, end, "GATT: writing P2pInfo len=");
        fmt_u32(&p, end, (uint32_t)pn);
        fmt_str(&p, end, " freq=");
        fmt_u32(&p, end, freq_mhz);
        *p = 0;
        if (log_fn) log_fn(msg);
    }
    if (log_fn) {
        char psnip[120];
        int sn = (pn < 105) ? pn : 105;
        mta_strcopy(psnip, "P2P: ", sizeof(psnip));
        mta_memcpy(psnip + 5, p2p_json, (size_t)sn);
        psnip[5 + sn] = 0;
        log_fn(psnip);
    }

    g_gatt_wr_done = 0;
    g_gatt_wr_err = 0;
    OS_LockStack();
    wr_u16(g_gatt_tok, 0x10u, hdl_p2p);
    wr_u16(g_gatt_tok, 0x12u, (uint16_t)pn);
    wr_u16(g_gatt_tok, 0x14u, 0);
    wr_u32(g_gatt_tok, 0x18u, (uint32_t)p2p_json);
    rc = GATT_CLIENT_WriteChar(g_gatt_tok);
    OS_UnlockStack();

    if (rc != 0 && rc != 2) {
        log_kv_hex(log_fn, "GATT: WriteChar fail rc=0x", (uint32_t)rc, 2, NULL, 0, 0);
        ret = -21;
        goto cleanup;
    }
    waited = 0;
    while (!g_gatt_wr_done && waited < 5000u) {
        if (stop_flag && *stop_flag) { ret = -2; goto cleanup; }
        OS_Sleep(20);
        waited += 20;
    }
    if (!g_gatt_wr_done) {
        if (log_fn) log_fn("GATT: WriteChar timeout");
        ret = -22;
        goto cleanup;
    }
    if (g_gatt_wr_err != 0) {
        log_kv_hex(log_fn, "GATT: WriteChar err=0x", g_gatt_wr_err, 2, NULL, 0, 0);
        ret = -23;
        goto cleanup;
    }
    if (log_fn) log_fn("GATT: P2pInfo written OK!");
    OS_Sleep(800); /* allow Android/Honor/vivo/Xiaomi/OnePlus GATT server to process write before link drop */
    ret = 0;

cleanup:
    if (gatt_up) {
        GATT_CLIENT_Disconnect(g_gatt_tok);
        OS_Sleep(50);
    }
    if (cmgr_link) {
        CMGR_RemoveDataLink(g_cmgr_h);
        OS_Sleep(50);
    }
    if (cmgr_reg) {
        CMGR_DeregisterHandler(g_cmgr_h);
    }
    return ret;
}
