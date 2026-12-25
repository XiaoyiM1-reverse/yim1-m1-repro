#ifndef MTA_TLS_H
#define MTA_TLS_H

#include <stdint.h>
#include <stddef.h>
#include "mta_crypto.h"

/* Minimal TLS 1.2 Server supporting TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256 (0xC02B).
 * Uses caller-provided I/O callbacks so it runs identically on Yi M1 BSD sockets and PC tests. */

typedef int (*mta_io_read_fn)(void *ctx, uint8_t *buf, int len);
typedef int (*mta_io_write_fn)(void *ctx, const uint8_t *buf, int len);

#define MTA_TLS_REC_MAX  2048

typedef struct {
    void *io_ctx;
    mta_io_read_fn  io_read;
    mta_io_write_fn io_write;
    mta_rng_ctx *rng;

    /* Negotiated keys */
    uint8_t client_write_key[16];
    uint8_t server_write_key[16];
    uint8_t client_write_iv[4];
    uint8_t server_write_iv[4];
    uint64_t client_seq;
    uint64_t server_seq;

    int established;
    int closed;

    /* Internal plain-text read buffer for partial reads */
    uint8_t rx_buf[MTA_TLS_REC_MAX];
    size_t  rx_pos;
    size_t  rx_len;

    /* Handshake state */
    uint8_t client_random[32];
    uint8_t server_random[32];
    uint8_t master_secret[48];
    mta_sha256_ctx hs_hash;

    /* Record scratch buffers */
    uint8_t rec_in[MTA_TLS_REC_MAX + 64];
    uint8_t rec_out[MTA_TLS_REC_MAX + 64];
} mta_tls_conn;

/* Perform TLS 1.2 server handshake. Returns 0 on success, <0 on error. */
int mta_tls_accept(mta_tls_conn *c, void *io_ctx,
                   mta_io_read_fn rd, mta_io_write_fn wr,
                   mta_rng_ctx *rng);

/* Read decrypted application data. Returns bytes read, 0 on EOF/close, <0 on error. */
int mta_tls_read(mta_tls_conn *c, uint8_t *buf, int max_len);

/* Write and encrypt application data (auto-chunks into records). Returns len on success, <0 on error. */
int mta_tls_write(mta_tls_conn *c, const uint8_t *buf, int len);

/* Send TLS close_notify alert. */
void mta_tls_close(mta_tls_conn *c);

#endif
