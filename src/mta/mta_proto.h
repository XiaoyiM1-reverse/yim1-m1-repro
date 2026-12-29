#ifndef MTA_PROTO_H
#define MTA_PROTO_H

#include <stdint.h>
#include <stddef.h>
#include "mta_crypto.h"
#include "mta_tls.h"

/* MTA BLE UUIDs (matching est/mtapy constants.py) */
#define MTA_ADV_UUID16      0x3331u
#define MTA_SVC_UUID16      0x9955u
#define MTA_CHAR_STATUS16   0x9954u
#define MTA_CHAR_P2P16      0x9953u

#define MTA_PORT_DEFAULT    8443u
#define MTA_AES_IV          "0102030405060708"

/* File entry to send */
typedef struct {
    char     path[64];      /* SD card path or host path */
    char     name[48];      /* display filename inside ZIP ("0/YI000001.JPG") */
    char     mime[32];      /* e.g. "image/jpeg", "video/mp4" */
    uint32_t size;
    uint32_t crc32;         /* filled during streaming */
    uint32_t local_off;     /* offset of local file header in ZIP stream */
} mta_file_item;

/* BLE DeviceInfo parsed from CHAR_STATUS (0x9954) */
typedef struct {
    int  state;
    char mac[24];
    char key_b64[200];      /* Base64 X.509 SPKI DER P-256 pubkey */
    int  has_key;
} mta_device_info;

/* Parse DeviceInfo JSON from CHAR_STATUS read */
int mta_parse_device_info(const char *json, size_t len, mta_device_info *out);

/* Build encrypted P2pInfo JSON for CHAR_P2P (0x9953) write.
 * If peer->has_key, encrypts ssid/psk/mac with ECDH P-256 + AES-256-CTR (IV="0102030405060708").
 * Optionally appends freq (MHz), name, and count for modern OEM MTA v1 receivers (Honor/vivo/Meizu).
 * Returns length written to out_json, or <0 on error. */
int mta_build_p2p_info(mta_rng_ctx *rng,
                       const mta_device_info *peer,
                       const char *id_hex,
                       const char *ssid,
                       const char *psk,
                       const char *mac,
                       uint16_t port,
                       uint32_t freq_mhz,
                       const char *dev_name,
                       uint32_t file_count,
                       char *out_json, size_t out_cap);

/* WebSocket helpers over an established mta_tls_conn */
int mta_ws_accept(mta_tls_conn *tls, const char *http_req);
int mta_ws_send_text(mta_tls_conn *tls, const char *text, size_t len);
/* Returns payload length (>0 text), 0 on close/ping handled, <0 on error */
int mta_ws_recv_text(mta_tls_conn *tls, char *buf, size_t cap, int *is_close);

/* MTA SenderProtocol signaling messages */
int mta_fmt_version_negotiation(int msg_id, int version, char *out, size_t cap);
int mta_fmt_send_request(int msg_id,
                         const char *task_id,
                         const char *sender_id,
                         const char *sender_name,
                         const mta_file_item *files, int file_count,
                         char *out, size_t cap);
int mta_fmt_status_ack(int msg_id, char *out, size_t cap);

/* Parse "type:id:name?json" -> returns 0 on success */
int mta_ws_parse_msg(const char *text,
                     char *type, size_t type_cap,
                     int *msg_id,
                     char *name, size_t name_cap,
                     const char **json_out);

/* Tiny JSON field extractors */
int mta_json_get_str(const char *json, const char *key, char *out, size_t cap);
int mta_json_get_int(const char *json, const char *key, int *out);

/* Streaming ZIP Store (method=0, data descriptor flag=0x08) over HTTP chunked TLS */
typedef int (*mta_file_read_fn)(void *ctx, int file_idx, uint32_t off, uint8_t *buf, int len);
typedef void (*mta_progress_fn)(void *ctx, uint32_t sent_bytes, uint32_t total_bytes);

int mta_http_send_zip(mta_tls_conn *tls,
                      mta_file_item *files, int file_count,
                      void *file_ctx, mta_file_read_fn read_fn,
                      mta_progress_fn progress_fn,
                      uint8_t *scratch, int scratch_size);

/* Read HTTP request headers from TLS until "\r\n\r\n". Returns len or <0. */
int mta_http_read_headers(mta_tls_conn *tls, char *buf, int cap);

#endif
