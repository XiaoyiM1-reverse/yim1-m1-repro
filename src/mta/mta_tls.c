#include "mta_tls.h"
#include "mta_cert.h"

#define TLS_CT_CCS        20
#define TLS_CT_ALERT      21
#define TLS_CT_HANDSHAKE  22
#define TLS_CT_APPDATA    23

#define TLS_HS_CLIENT_HELLO       1
#define TLS_HS_SERVER_HELLO       2
#define TLS_HS_CERTIFICATE        11
#define TLS_HS_SERVER_KEY_EXCH    12
#define TLS_HS_SERVER_HELLO_DONE  14
#define TLS_HS_CLIENT_KEY_EXCH    16
#define TLS_HS_FINISHED           20

#define TLS_CIPHER_ECDHE_ECDSA_AES128_GCM_SHA256 0xC02Bu

static void put_be16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)(v >> 8); p[1] = (uint8_t)v; }
static void put_be24(uint8_t *p, uint32_t v) { p[0] = (uint8_t)(v >> 16); p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)v; }
static void put_be64(uint8_t *p, uint64_t v) {
    for (int i = 7; i >= 0; i--) { p[i] = (uint8_t)v; v >>= 8; }
}
static uint16_t get_be16(const uint8_t *p) { return (uint16_t)(((uint16_t)p[0] << 8) | p[1]); }
static uint32_t get_be24(const uint8_t *p) { return ((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | p[2]; }

static int io_read_exact(mta_tls_conn *c, uint8_t *buf, int len) {
    int got = 0;
    while (got < len) {
        int r = c->io_read(c->io_ctx, buf + got, len - got);
        if (r <= 0) return -1;
        got += r;
    }
    return got;
}

static int io_write_exact(mta_tls_conn *c, const uint8_t *buf, int len) {
    int sent = 0;
    while (sent < len) {
        int r = c->io_write(c->io_ctx, buf + sent, len - sent);
        if (r <= 0) return -1;
        sent += r;
    }
    return sent;
}

static int send_record_plain(mta_tls_conn *c, uint8_t ct, const uint8_t *data, size_t len) {
    uint8_t hdr[5] = { ct, 0x03, 0x03, (uint8_t)(len >> 8), (uint8_t)len };
    if (io_write_exact(c, hdr, 5) < 0) return -1;
    if (len > 0 && io_write_exact(c, data, (int)len) < 0) return -1;
    return 0;
}

static int send_record_enc(mta_tls_conn *c, uint8_t ct, const uint8_t *pt, size_t len) {
    if (len > MTA_TLS_REC_MAX) return -1;
    uint8_t nonce[12], aad[13];
    mta_memcpy(nonce, c->server_write_iv, 4);
    put_be64(nonce + 4, c->server_seq);

    aad[0] = (uint8_t)(c->server_seq >> 56); aad[1] = (uint8_t)(c->server_seq >> 48);
    aad[2] = (uint8_t)(c->server_seq >> 40); aad[3] = (uint8_t)(c->server_seq >> 32);
    aad[4] = (uint8_t)(c->server_seq >> 24); aad[5] = (uint8_t)(c->server_seq >> 16);
    aad[6] = (uint8_t)(c->server_seq >> 8);  aad[7] = (uint8_t)(c->server_seq);
    aad[8] = ct; aad[9] = 0x03; aad[10] = 0x03;
    put_be16(aad + 11, (uint16_t)len);

    size_t wire_len = 8 + len + 16;
    c->rec_out[0] = ct; c->rec_out[1] = 0x03; c->rec_out[2] = 0x03;
    put_be16(c->rec_out + 3, (uint16_t)wire_len);
    put_be64(c->rec_out + 5, c->server_seq);
    mta_aes128_gcm_encrypt(c->server_write_key, nonce, aad, 13,
                           pt, c->rec_out + 13, len, c->rec_out + 13 + len);
    c->server_seq++;
    return io_write_exact(c, c->rec_out, (int)(5 + wire_len)) < 0 ? -1 : 0;
}

static int recv_record_raw(mta_tls_conn *c, uint8_t *ct, uint8_t *buf, size_t *out_len) {
    uint8_t hdr[5];
    if (io_read_exact(c, hdr, 5) < 0) return -1;
    *ct = hdr[0];
    size_t len = get_be16(hdr + 3);
    if (len > sizeof(c->rec_in)) return -1;
    if (len > 0 && io_read_exact(c, buf, (int)len) < 0) return -1;
    *out_len = len;
    return 0;
}

static int recv_record_dec(mta_tls_conn *c, uint8_t *ct, uint8_t *pt, size_t *pt_len) {
    size_t wire_len = 0;
    if (recv_record_raw(c, ct, c->rec_in, &wire_len) < 0) return -1;
    if (wire_len < 24) return -1;
    size_t len = wire_len - 24;
    uint8_t nonce[12], aad[13];
    mta_memcpy(nonce, c->client_write_iv, 4);
    mta_memcpy(nonce + 4, c->rec_in, 8);
    put_be64(aad, c->client_seq);
    aad[8] = *ct; aad[9] = 0x03; aad[10] = 0x03;
    put_be16(aad + 11, (uint16_t)len);
    if (mta_aes128_gcm_decrypt(c->client_write_key, nonce, aad, 13,
                               c->rec_in + 8, pt, len, c->rec_in + 8 + len) != 0)
        return -1;
    c->client_seq++;
    *pt_len = len;
    return 0;
}

static int hs_send(mta_tls_conn *c, uint8_t type, const uint8_t *body, size_t len, int enc) {
    if (len + 4 > sizeof(c->rec_out) - 64) return -1;
    uint8_t msg[MTA_TLS_REC_MAX];
    msg[0] = type;
    put_be24(msg + 1, (uint32_t)len);
    if (len > 0) mta_memcpy(msg + 4, body, len);
    mta_sha256_update(&c->hs_hash, msg, 4 + len);
    if (enc) return send_record_enc(c, TLS_CT_HANDSHAKE, msg, 4 + len);
    return send_record_plain(c, TLS_CT_HANDSHAKE, msg, 4 + len);
}

static int hs_hash_snapshot(const mta_tls_conn *c, uint8_t out[32]) {
    mta_sha256_ctx copy = c->hs_hash;
    mta_sha256_final(&copy, out);
    return 0;
}

int mta_tls_accept(mta_tls_conn *c, void *io_ctx,
                   mta_io_read_fn rd, mta_io_write_fn wr,
                   mta_rng_ctx *rng) {
    mta_memset(c, 0, sizeof(*c));
    c->io_ctx = io_ctx;
    c->io_read = rd;
    c->io_write = wr;
    c->rng = rng;
    mta_sha256_init(&c->hs_hash);

    /* 1. Receive ClientHello */
    uint8_t ct = 0;
    size_t rlen = 0;
    if (recv_record_raw(c, &ct, c->rec_in, &rlen) < 0 || ct != TLS_CT_HANDSHAKE || rlen < 42)
        return -1;
    if (c->rec_in[0] != TLS_HS_CLIENT_HELLO) return -1;
    size_t ch_len = get_be24(c->rec_in + 1);
    if (4 + ch_len > rlen) return -1;
    mta_sha256_update(&c->hs_hash, c->rec_in, 4 + ch_len);

    const uint8_t *p = c->rec_in + 4;
    const uint8_t *end = p + ch_len;
    if (p + 34 > end) return -1;
    /* Require TLS 1.2 (0x0303) */
    uint16_t cli_ver = get_be16(p);
    if (cli_ver < 0x0303) return -1;
    mta_memcpy(c->client_random, p + 2, 32);
    p += 34;
    if (p + 1 > end) return -1;
    uint8_t sid_len = *p++;
    if (p + sid_len + 2 > end) return -1;
    p += sid_len;
    uint16_t cs_len = get_be16(p); p += 2;
    if (p + cs_len + 1 > end) return -1;
    int has_cipher = 0;
    for (uint16_t i = 0; i + 1 < cs_len; i += 2) {
        if (get_be16(p + i) == TLS_CIPHER_ECDHE_ECDSA_AES128_GCM_SHA256)
            has_cipher = 1;
    }
    if (!has_cipher) return -2;

    /* 2. Send ServerHello (with RFC 5746 empty renegotiation_info extension 0xFF01) */
    mta_rng_bytes(rng, c->server_random, 32);
    uint8_t sh[38 + 7];
    sh[0] = 0x03; sh[1] = 0x03;
    mta_memcpy(sh + 2, c->server_random, 32);
    sh[34] = 0x00; /* session id len */
    put_be16(sh + 35, TLS_CIPHER_ECDHE_ECDSA_AES128_GCM_SHA256);
    sh[37] = 0x00; /* compression null */
    put_be16(sh + 38, 5);      /* extensions total length */
    put_be16(sh + 40, 0xFF01); /* renegotiation_info */
    put_be16(sh + 42, 1);      /* ext data len */
    sh[44] = 0x00;             /* empty renegotiated_connection */
    if (hs_send(c, TLS_HS_SERVER_HELLO, sh, sizeof(sh), 0) < 0) return -3;

    /* 3. Send Certificate */
    uint8_t cert_msg[sizeof(MTA_CERT_DER) + 6];
    size_t clen = sizeof(MTA_CERT_DER);
    put_be24(cert_msg + 0, (uint32_t)(clen + 3));
    put_be24(cert_msg + 3, (uint32_t)clen);
    mta_memcpy(cert_msg + 6, MTA_CERT_DER, clen);
    if (hs_send(c, TLS_HS_CERTIFICATE, cert_msg, 6 + clen, 0) < 0) return -4;

    /* 4. Send ServerKeyExchange (ephemeral ECDHE P-256 signed with cert key) */
    uint8_t eph_priv[32], eph_pub[65];
    if (mta_p256_keygen(rng, eph_priv, eph_pub) != 0) return -5;
    uint8_t params[69];
    params[0] = 0x03; /* named_curve */
    put_be16(params + 1, 0x0017); /* secp256r1 */
    params[3] = 65;
    mta_memcpy(params + 4, eph_pub, 65);

    /* Sign SHA256(client_random || server_random || params) */
    mta_sha256_ctx sc;
    uint8_t shash[32], sig_der[80];
    size_t sig_len = 0;
    mta_sha256_init(&sc);
    mta_sha256_update(&sc, c->client_random, 32);
    mta_sha256_update(&sc, c->server_random, 32);
    mta_sha256_update(&sc, params, sizeof(params));
    mta_sha256_final(&sc, shash);
    if (mta_p256_ecdsa_sign_der(rng, MTA_CERT_PRIV, shash, sig_der, &sig_len) != 0) return -6;

    uint8_t ske[sizeof(params) + 4 + 80];
    mta_memcpy(ske, params, sizeof(params));
    ske[sizeof(params) + 0] = 0x04; /* SHA256 */
    ske[sizeof(params) + 1] = 0x03; /* ECDSA */
    put_be16(ske + sizeof(params) + 2, (uint16_t)sig_len);
    mta_memcpy(ske + sizeof(params) + 4, sig_der, sig_len);
    if (hs_send(c, TLS_HS_SERVER_KEY_EXCH, ske, sizeof(params) + 4 + sig_len, 0) < 0) return -7;

    /* 5. Send ServerHelloDone */
    if (hs_send(c, TLS_HS_SERVER_HELLO_DONE, NULL, 0, 0) < 0) return -8;

    /* 6. Receive ClientKeyExchange */
    if (recv_record_raw(c, &ct, c->rec_in, &rlen) < 0 || ct != TLS_CT_HANDSHAKE || rlen < 5)
        return -9;
    if (c->rec_in[0] != TLS_HS_CLIENT_KEY_EXCH) return -10;
    size_t cke_len = get_be24(c->rec_in + 1);
    if (4 + cke_len > rlen || cke_len < 66 || c->rec_in[4] != 65) return -11;
    mta_sha256_update(&c->hs_hash, c->rec_in, 4 + cke_len);

    uint8_t premaster[32];
    if (mta_p256_ecdh(eph_priv, c->rec_in + 5, premaster) != 0) return -12;

    /* Derive master_secret and key_block */
    uint8_t seed[64];
    mta_memcpy(seed, c->client_random, 32);
    mta_memcpy(seed + 32, c->server_random, 32);
    mta_tls_prf(premaster, 32, "master secret", seed, 64, c->master_secret, 48);

    mta_memcpy(seed, c->server_random, 32);
    mta_memcpy(seed + 32, c->client_random, 32);
    uint8_t kb[40];
    mta_tls_prf(c->master_secret, 48, "key expansion", seed, 64, kb, 40);
    mta_memcpy(c->client_write_key, kb + 0,  16);
    mta_memcpy(c->server_write_key, kb + 16, 16);
    mta_memcpy(c->client_write_iv,  kb + 32, 4);
    mta_memcpy(c->server_write_iv,  kb + 36, 4);
    c->client_seq = 0;
    c->server_seq = 0;

    /* 7. Receive ChangeCipherSpec */
    if (recv_record_raw(c, &ct, c->rec_in, &rlen) < 0 || ct != TLS_CT_CCS || rlen != 1)
        return -13;

    /* 8. Receive encrypted client Finished */
    uint8_t fin_pt[64];
    size_t fin_len = 0;
    if (recv_record_dec(c, &ct, fin_pt, &fin_len) < 0 || ct != TLS_CT_HANDSHAKE || fin_len != 16)
        return -14;
    if (fin_pt[0] != TLS_HS_FINISHED || get_be24(fin_pt + 1) != 12) return -15;

    uint8_t h_cli[32], exp_cli[12];
    hs_hash_snapshot(c, h_cli);
    mta_tls_prf(c->master_secret, 48, "client finished", h_cli, 32, exp_cli, 12);
    if (mta_memcmp(fin_pt + 4, exp_cli, 12) != 0) return -16;
    mta_sha256_update(&c->hs_hash, fin_pt, 16);

    /* 9. Send ChangeCipherSpec + encrypted server Finished */
    uint8_t ccs = 1;
    if (send_record_plain(c, TLS_CT_CCS, &ccs, 1) < 0) return -17;

    uint8_t h_srv[32], srv_fin[12];
    hs_hash_snapshot(c, h_srv);
    mta_tls_prf(c->master_secret, 48, "server finished", h_srv, 32, srv_fin, 12);
    if (hs_send(c, TLS_HS_FINISHED, srv_fin, 12, 1) < 0) return -18;

    c->established = 1;
    return 0;
}

int mta_tls_read(mta_tls_conn *c, uint8_t *buf, int max_len) {
    if (!c->established || c->closed || max_len <= 0) return 0;
    if (c->rx_pos < c->rx_len) {
        size_t avail = c->rx_len - c->rx_pos;
        size_t take = (avail > (size_t)max_len) ? (size_t)max_len : avail;
        mta_memcpy(buf, c->rx_buf + c->rx_pos, take);
        c->rx_pos += take;
        return (int)take;
    }
    for (;;) {
        uint8_t ct = 0;
        size_t plen = 0;
        if (recv_record_dec(c, &ct, c->rx_buf, &plen) < 0) {
            c->closed = 1;
            return -1;
        }
        if (ct == TLS_CT_ALERT) {
            c->closed = (plen >= 2) ? (0x10000 | ((int)c->rx_buf[0] << 8) | (int)c->rx_buf[1]) : 1;
            return 0;
        }
        if (ct == TLS_CT_APPDATA) {
            if (plen == 0) continue;
            c->rx_pos = 0;
            c->rx_len = plen;
            size_t take = (plen > (size_t)max_len) ? (size_t)max_len : plen;
            mta_memcpy(buf, c->rx_buf, take);
            c->rx_pos = take;
            return (int)take;
        }
    }
}

int mta_tls_write(mta_tls_conn *c, const uint8_t *buf, int len) {
    if (!c->established || c->closed) return -1;
    int sent = 0;
    while (sent < len) {
        int chunk = len - sent;
        if (chunk > MTA_TLS_REC_MAX) chunk = MTA_TLS_REC_MAX;
        if (send_record_enc(c, TLS_CT_APPDATA, buf + sent, (size_t)chunk) < 0) {
            c->closed = 1;
            return -1;
        }
        sent += chunk;
    }
    return sent;
}

void mta_tls_close(mta_tls_conn *c) {
    if (c->established && !c->closed) {
        uint8_t alert[2] = { 1, 0 }; /* warning: close_notify */
        send_record_enc(c, TLS_CT_ALERT, alert, 2);
    }
    c->closed = 1;
}
