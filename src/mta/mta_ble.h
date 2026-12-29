#ifndef MTA_BLE_H
#define MTA_BLE_H

#include <stdint.h>
#include <stddef.h>
#include "mta_proto.h"

#define MTA_BLE_MAX_DEVS  16

/* Multi-brand MTA BLE Service UUIDs & Manufacturer IDs */
#define MTA_ADV_UUID_V1      0x3331u  /* Xiaomi / ASUS / CatShare / EasyShare / mtapy */
#define MTA_ADV_UUID_V2_A    0x3333u  /* OnePlus / OPPO / realme */
#define MTA_ADV_UUID_V2_B    0x3334u  /* OnePlus / OPPO / realme */
#define MTA_ADV_UUID_XIAOMI  0xFDAAu  /* Xiaomi HyperOS / Mi Share Service Data */
#define MTA_ADV_UUID_LEGACY  0xFFFFu  /* Legacy MTA Scan Response Service Data */
#define MTA_MANUF_XIAOMI     0x038Fu  /* Xiaomi Manufacturer Data ID */

/* MTA GATT Service & Characteristic UUIDs (16-bit base) */
#define MTA_GATT_SVC_UUID    0x9955u
#define MTA_GATT_CHAR_STATUS 0x9954u
#define MTA_GATT_CHAR_P2P    0x9953u

typedef struct {
    uint8_t addr[6];
    uint8_t addr_type;
    int8_t  rssi;
    uint8_t adv_type;
    uint8_t is_mta;         /* 1 if ad data matches any MTA UUID */
    uint8_t mta_ver;        /* 0 none, 1 v1 (0x3331/0xFFFF), 2 v2 (0x3333/0x3334), 3 xiaomi (0xFDAA/0x038F) */
    uint8_t brand_id;       /* 0 unknown, 10..19 OPPO/realme, 20..29 vivo, 30..39 Xiaomi, 41..45 OnePlus */
    char    sender_id[8];   /* optional extracted 4-hex ID */
    char    name[32];
} mta_ble_dev;

/* Raw BlueSDK MeLeEvent snapshot (full 76 bytes = 0x4C) for \MTA.LOG debugging */
#define MTA_RAW_EV_MAX  16
typedef struct {
    uint32_t seq;
    uint32_t etype;
    uint8_t  bytes[76];
} mta_raw_ev;

typedef struct {
    uint32_t bt_inited;
    uint32_t cmd_pend_pre;
    int32_t  r0_dis;
    int32_t  r1_param;
    uint8_t  st1_param;
    int32_t  r2_en;
    uint8_t  st2_en;
    uint32_t cb_total;
    int32_t  raw_saved;
} mta_scan_diag;

typedef void (*mta_ble_log_fn)(const char *msg);

/* Scan BLE advertisements for `duration_ms` (interruptible via `stop_flag`).
 * Fills `out` (MTA devices sorted first by RSSI desc), optional `raw_out` snapshot buffer, and `diag`. */
int m1_ble_scan(mta_ble_dev *out, int max_devs, uint32_t duration_ms,
                volatile uint32_t *stop_flag,
                mta_raw_ev *raw_out, mta_scan_diag *diag,
                mta_ble_log_fn log_fn);

/* Connect to target MTA device via BlueSDK CMGR + GATT Client:
 *   Discover 0x9955 -> Discover 0x9954/0x9953 -> Read 0x9954 -> ECDH+AES-256-CTR -> Write 0x9953 -> Disconnect.
 * Returns 0 on success, <0 on failure. */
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
                     mta_ble_log_fn log_fn);

#endif
