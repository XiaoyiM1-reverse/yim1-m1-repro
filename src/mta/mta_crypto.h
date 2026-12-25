#ifndef MTA_CRYPTO_H
#define MTA_CRYPTO_H

#include <stdint.h>
#include <stddef.h>

/* Freestanding-safe memory helpers */
void mta_memcpy(void *dst, const void *src, size_t n);
void mta_memset(void *dst, int v, size_t n);
int  mta_memcmp(const void *a, const void *b, size_t n);
size_t mta_strlen(const char *s);
int  mta_strcmp(const char *a, const char *b);
int  mta_strncmp(const char *a, const char *b, size_t n);
void mta_strcopy(char *dst, const char *src, size_t cap);

/* CRC32 (IEEE 802.3, for ZIP) */
uint32_t mta_crc32_update(uint32_t crc, const uint8_t *data, size_t len);
uint32_t mta_crc32_final(uint32_t crc);

/* Base64 */
size_t mta_b64_encode(const uint8_t *in, size_t in_len, char *out, size_t out_cap);
int    mta_b64_decode(const char *in, size_t in_len, uint8_t *out, size_t out_cap);

/* SHA-1 (for WebSocket Sec-WebSocket-Accept) */
typedef struct {
    uint32_t state[5];
    uint64_t count;
    uint8_t  buf[64];
} mta_sha1_ctx;
void mta_sha1_init(mta_sha1_ctx *ctx);
void mta_sha1_update(mta_sha1_ctx *ctx, const uint8_t *data, size_t len);
void mta_sha1_final(mta_sha1_ctx *ctx, uint8_t out[20]);
void mta_sha1(const uint8_t *data, size_t len, uint8_t out[20]);

/* SHA-256 & HMAC-SHA256 & TLS 1.2 PRF */
typedef struct {
    uint32_t state[8];
    uint64_t count;
    uint8_t  buf[64];
} mta_sha256_ctx;
void mta_sha256_init(mta_sha256_ctx *ctx);
void mta_sha256_update(mta_sha256_ctx *ctx, const uint8_t *data, size_t len);
void mta_sha256_final(mta_sha256_ctx *ctx, uint8_t out[32]);
void mta_sha256(const uint8_t *data, size_t len, uint8_t out[32]);

void mta_hmac_sha256(const uint8_t *key, size_t key_len,
                     const uint8_t *msg, size_t msg_len, uint8_t out[32]);
void mta_tls_prf(const uint8_t *secret, size_t secret_len,
                 const char *label,
                 const uint8_t *seed, size_t seed_len,
                 uint8_t *out, size_t out_len);

/* AES-128 & AES-256 */
typedef struct {
    uint32_t rk[60];
    int nr;
} mta_aes_ctx;
void mta_aes_init(mta_aes_ctx *ctx, const uint8_t *key, int key_bits);
void mta_aes_encrypt_block(const mta_aes_ctx *ctx, const uint8_t in[16], uint8_t out[16]);

/* AES-256-CTR (MTA BLE P2pInfo encryption, IV = "0102030405060708") */
void mta_aes256_ctr(const uint8_t key[32], const uint8_t iv[16],
                    const uint8_t *in, uint8_t *out, size_t len);

/* AES-128-GCM (TLS 1.2 TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256) */
void mta_aes128_gcm_encrypt(const uint8_t key[16], const uint8_t iv[12],
                            const uint8_t *aad, size_t aad_len,
                            const uint8_t *pt, uint8_t *ct, size_t len,
                            uint8_t tag[16]);
int  mta_aes128_gcm_decrypt(const uint8_t key[16], const uint8_t iv[12],
                            const uint8_t *aad, size_t aad_len,
                            const uint8_t *ct, uint8_t *pt, size_t len,
                            const uint8_t tag[16]);

/* Deterministic / seeded CSPRNG (SHA-256 counter DRBG) */
typedef struct {
    uint8_t key[32];
    uint32_t ctr;
} mta_rng_ctx;
void mta_rng_seed(mta_rng_ctx *rng, const uint8_t *seed, size_t seed_len);
void mta_rng_bytes(mta_rng_ctx *rng, uint8_t *out, size_t len);

/* ECC P-256 (secp256r1) */
extern const uint8_t MTA_P256_SPKI_PREFIX[26];
int mta_p256_keygen(mta_rng_ctx *rng, uint8_t priv[32], uint8_t pub65[65]);
int mta_p256_pub_from_priv(const uint8_t priv[32], uint8_t pub65[65]);
int mta_p256_ecdh(const uint8_t priv[32], const uint8_t peer_pub65[65], uint8_t secret[32]);
int mta_p256_ecdsa_sign_der(mta_rng_ctx *rng, const uint8_t priv[32],
                            const uint8_t hash[32], uint8_t *der, size_t *der_len);
int mta_p256_spki_decode(const uint8_t *der, size_t der_len, uint8_t pub65[65]);
void mta_p256_spki_encode(const uint8_t pub65[65], uint8_t der[91]);

#endif
