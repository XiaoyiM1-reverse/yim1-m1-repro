#include "mta_crypto.h"

/* ---------------------------------------------------------- memory helpers */
void mta_memcpy(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    while (n--) *d++ = *s++;
}
void mta_memset(void *dst, int v, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    while (n--) *d++ = (uint8_t)v;
}
int mta_memcmp(const void *a, const void *b, size_t n) {
    const uint8_t *x = (const uint8_t *)a, *y = (const uint8_t *)b;
    while (n--) {
        if (*x != *y) return (int)*x - (int)*y;
        x++; y++;
    }
    return 0;
}
size_t mta_strlen(const char *s) {
    size_t n = 0;
    while (s[n]) n++;
    return n;
}
int mta_strcmp(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return (unsigned char)*a - (unsigned char)*b;
}
int mta_strncmp(const char *a, const char *b, size_t n) {
    while (n--) {
        if (*a != *b || !*a) return (unsigned char)*a - (unsigned char)*b;
        a++; b++;
    }
    return 0;
}
void mta_strcopy(char *dst, const char *src, size_t cap) {
    size_t i = 0;
    if (!cap) return;
    while (src[i] && i + 1 < cap) { dst[i] = src[i]; i++; }
    dst[i] = 0;
}

static inline uint32_t load_be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8)  | ((uint32_t)p[3]);
}
static inline void store_be32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16);
    p[2] = (uint8_t)(v >> 8);  p[3] = (uint8_t)(v);
}
static inline uint32_t rotl32(uint32_t x, int n) { return (x << n) | (x >> (32 - n)); }
static inline uint32_t rotr32(uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }

/* ------------------------------------------------------------------- CRC32 */
static const uint32_t CRC32_T4[16] = {
    0x00000000u, 0x1DB71064u, 0x3B6E20C8u, 0x26D930ACu,
    0x76DC4190u, 0x6B6B51F4u, 0x4DB26158u, 0x5005713Cu,
    0xEDB88320u, 0xF00F9344u, 0xD6D6A3E8u, 0xCB61B38Cu,
    0x9B64C2B0u, 0x86D3D2D4u, 0xA00AE278u, 0xBDBDF21Cu,
};
uint32_t mta_crc32_update(uint32_t crc, const uint8_t *data, size_t len) {
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        crc = (crc >> 4) ^ CRC32_T4[crc & 0x0Fu];
        crc = (crc >> 4) ^ CRC32_T4[crc & 0x0Fu];
    }
    return crc;
}
uint32_t mta_crc32_final(uint32_t crc) { return crc ^ 0xFFFFFFFFu; }

/* ------------------------------------------------------------------ Base64 */
static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

size_t mta_b64_encode(const uint8_t *in, size_t in_len, char *out, size_t out_cap) {
    size_t i = 0, o = 0;
    while (i < in_len && o + 4 < out_cap) {
        uint32_t a = in[i++];
        uint32_t b = (i < in_len) ? in[i++] : 0;
        uint32_t c = (i < in_len) ? in[i++] : 0;
        size_t pad = (i > in_len) ? (size_t)(i - in_len) : 0;
        (void)pad;
        uint32_t n = (a << 16) | (b << 8) | c;
        out[o++] = B64[(n >> 18) & 63];
        out[o++] = B64[(n >> 12) & 63];
        out[o++] = B64[(n >> 6)  & 63];
        out[o++] = B64[n & 63];
    }
    size_t mod = in_len % 3;
    if (mod == 1 && o >= 2) { out[o - 1] = '='; out[o - 2] = '='; }
    else if (mod == 2 && o >= 1) { out[o - 1] = '='; }
    if (o < out_cap) out[o] = 0;
    return o;
}

static int b64_val(char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+' || c == '-') return 62;
    if (c == '/' || c == '_') return 63;
    if (c == '=') return -2;
    return -1;
}

int mta_b64_decode(const char *in, size_t in_len, uint8_t *out, size_t out_cap) {
    size_t o = 0;
    int q[4], qn = 0;
    for (size_t i = 0; i < in_len; i++) {
        int v = b64_val(in[i]);
        if (v == -1) continue;
        q[qn++] = v;
        if (qn == 4) {
            if (q[0] < 0 || q[1] < 0) return -1;
            if (o >= out_cap) return -1;
            out[o++] = (uint8_t)((q[0] << 2) | (q[1] >> 4));
            if (q[2] >= 0) {
                if (o >= out_cap) return -1;
                out[o++] = (uint8_t)(((q[1] & 15) << 4) | (q[2] >> 2));
                if (q[3] >= 0) {
                    if (o >= out_cap) return -1;
                    out[o++] = (uint8_t)(((q[2] & 3) << 6) | q[3]);
                }
            }
            qn = 0;
        }
    }
    return (int)o;
}

/* ------------------------------------------------------------------- SHA-1 */
static void sha1_block(uint32_t s[5], const uint8_t blk[64]) {
    uint32_t w[80];
    for (int i = 0; i < 16; i++) w[i] = load_be32(blk + 4 * i);
    for (int i = 16; i < 80; i++) w[i] = rotl32(w[i-3] ^ w[i-8] ^ w[i-14] ^ w[i-16], 1);
    uint32_t a = s[0], b = s[1], c = s[2], d = s[3], e = s[4];
    for (int i = 0; i < 80; i++) {
        uint32_t f, k;
        if (i < 20)      { f = (b & c) | ((~b) & d); k = 0x5A827999u; }
        else if (i < 40) { f = b ^ c ^ d;            k = 0x6ED9EBA1u; }
        else if (i < 60) { f = (b & c) | (b & d) | (c & d); k = 0x8F1BBCDCu; }
        else             { f = b ^ c ^ d;            k = 0xCA62C1D6u; }
        uint32_t t = rotl32(a, 5) + f + e + k + w[i];
        e = d; d = c; c = rotl32(b, 30); b = a; a = t;
    }
    s[0] += a; s[1] += b; s[2] += c; s[3] += d; s[4] += e;
}

void mta_sha1_init(mta_sha1_ctx *ctx) {
    ctx->state[0] = 0x67452301u; ctx->state[1] = 0xEFCDAB89u;
    ctx->state[2] = 0x98BADCFEu; ctx->state[3] = 0x10325476u;
    ctx->state[4] = 0xC3D2E1F0u; ctx->count = 0;
}
void mta_sha1_update(mta_sha1_ctx *ctx, const uint8_t *data, size_t len) {
    size_t idx = (size_t)(ctx->count & 63);
    ctx->count += len;
    while (len > 0) {
        size_t take = 64 - idx;
        if (take > len) take = len;
        mta_memcpy(ctx->buf + idx, data, take);
        idx += take; data += take; len -= take;
        if (idx == 64) { sha1_block(ctx->state, ctx->buf); idx = 0; }
    }
}
void mta_sha1_final(mta_sha1_ctx *ctx, uint8_t out[20]) {
    uint64_t bits = ctx->count * 8;
    uint8_t pad = 0x80;
    mta_sha1_update(ctx, &pad, 1);
    pad = 0;
    while ((ctx->count & 63) != 56) mta_sha1_update(ctx, &pad, 1);
    uint8_t lb[8];
    store_be32(lb, (uint32_t)(bits >> 32));
    store_be32(lb + 4, (uint32_t)bits);
    mta_sha1_update(ctx, lb, 8);
    for (int i = 0; i < 5; i++) store_be32(out + 4 * i, ctx->state[i]);
}
void mta_sha1(const uint8_t *data, size_t len, uint8_t out[20]) {
    mta_sha1_ctx c; mta_sha1_init(&c); mta_sha1_update(&c, data, len); mta_sha1_final(&c, out);
}

/* ----------------------------------------------------------------- SHA-256 */
static const uint32_t K256[64] = {
    0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
    0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
    0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
    0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
    0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
    0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
    0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
    0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u
};

static void sha256_block(uint32_t s[8], const uint8_t blk[64]) {
    uint32_t w[64];
    for (int i = 0; i < 16; i++) w[i] = load_be32(blk + 4 * i);
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = rotr32(w[i-15], 7) ^ rotr32(w[i-15], 18) ^ (w[i-15] >> 3);
        uint32_t s1 = rotr32(w[i-2], 17) ^ rotr32(w[i-2], 19)  ^ (w[i-2] >> 10);
        w[i] = w[i-16] + s0 + w[i-7] + s1;
    }
    uint32_t a=s[0],b=s[1],c=s[2],d=s[3],e=s[4],f=s[5],g=s[6],h=s[7];
    for (int i = 0; i < 64; i++) {
        uint32_t S1 = rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t t1 = h + S1 + ch + K256[i] + w[i];
        uint32_t S0 = rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = S0 + maj;
        h=g; g=f; f=e; e=d+t1; d=c; c=b; b=a; a=t1+t2;
    }
    s[0]+=a; s[1]+=b; s[2]+=c; s[3]+=d; s[4]+=e; s[5]+=f; s[6]+=g; s[7]+=h;
}

void mta_sha256_init(mta_sha256_ctx *ctx) {
    ctx->state[0]=0x6a09e667u; ctx->state[1]=0xbb67ae85u;
    ctx->state[2]=0x3c6ef372u; ctx->state[3]=0xa54ff53au;
    ctx->state[4]=0x510e527fu; ctx->state[5]=0x9b05688cu;
    ctx->state[6]=0x1f83d9abu; ctx->state[7]=0x5be0cd19u;
    ctx->count = 0;
}
void mta_sha256_update(mta_sha256_ctx *ctx, const uint8_t *data, size_t len) {
    size_t idx = (size_t)(ctx->count & 63);
    ctx->count += len;
    while (len > 0) {
        size_t take = 64 - idx;
        if (take > len) take = len;
        mta_memcpy(ctx->buf + idx, data, take);
        idx += take; data += take; len -= take;
        if (idx == 64) { sha256_block(ctx->state, ctx->buf); idx = 0; }
    }
}
void mta_sha256_final(mta_sha256_ctx *ctx, uint8_t out[32]) {
    uint64_t bits = ctx->count * 8;
    uint8_t pad = 0x80;
    mta_sha256_update(ctx, &pad, 1);
    pad = 0;
    while ((ctx->count & 63) != 56) mta_sha256_update(ctx, &pad, 1);
    uint8_t lb[8];
    store_be32(lb, (uint32_t)(bits >> 32));
    store_be32(lb + 4, (uint32_t)bits);
    mta_sha256_update(ctx, lb, 8);
    for (int i = 0; i < 8; i++) store_be32(out + 4 * i, ctx->state[i]);
}
void mta_sha256(const uint8_t *data, size_t len, uint8_t out[32]) {
    mta_sha256_ctx c; mta_sha256_init(&c); mta_sha256_update(&c, data, len); mta_sha256_final(&c, out);
}

void mta_hmac_sha256(const uint8_t *key, size_t key_len,
                     const uint8_t *msg, size_t msg_len, uint8_t out[32]) {
    uint8_t k[64], pad[64], inner[32];
    mta_memset(k, 0, 64);
    if (key_len > 64) mta_sha256(key, key_len, k);
    else mta_memcpy(k, key, key_len);
    for (int i = 0; i < 64; i++) pad[i] = k[i] ^ 0x36;
    mta_sha256_ctx c;
    mta_sha256_init(&c);
    mta_sha256_update(&c, pad, 64);
    mta_sha256_update(&c, msg, msg_len);
    mta_sha256_final(&c, inner);
    for (int i = 0; i < 64; i++) pad[i] = k[i] ^ 0x5c;
    mta_sha256_init(&c);
    mta_sha256_update(&c, pad, 64);
    mta_sha256_update(&c, inner, 32);
    mta_sha256_final(&c, out);
}

void mta_tls_prf(const uint8_t *secret, size_t secret_len,
                 const char *label,
                 const uint8_t *seed, size_t seed_len,
                 uint8_t *out, size_t out_len) {
    uint8_t ls[128], a[32], tmp[32 + 128];
    size_t ll = mta_strlen(label);
    mta_memcpy(ls, label, ll);
    mta_memcpy(ls + ll, seed, seed_len);
    size_t lsl = ll + seed_len;
    mta_hmac_sha256(secret, secret_len, ls, lsl, a);
    size_t pos = 0;
    while (pos < out_len) {
        uint8_t blk[32];
        mta_memcpy(tmp, a, 32);
        mta_memcpy(tmp + 32, ls, lsl);
        mta_hmac_sha256(secret, secret_len, tmp, 32 + lsl, blk);
        size_t take = out_len - pos;
        if (take > 32) take = 32;
        mta_memcpy(out + pos, blk, take);
        pos += take;
        if (pos < out_len) mta_hmac_sha256(secret, secret_len, a, 32, a);
    }
}

/* -------------------------------------------------------------------- CSPRNG */
void mta_rng_seed(mta_rng_ctx *rng, const uint8_t *seed, size_t seed_len) {
    mta_sha256(seed, seed_len, rng->key);
    rng->ctr = 1;
}
void mta_rng_bytes(mta_rng_ctx *rng, uint8_t *out, size_t len) {
    uint8_t inp[36], blk[32];
    while (len > 0) {
        mta_memcpy(inp, rng->key, 32);
        store_be32(inp + 32, rng->ctr++);
        mta_sha256(inp, 36, blk);
        size_t take = (len > 32) ? 32 : len;
        mta_memcpy(out, blk, take);
        out += take; len -= take;
    }
}

/* --------------------------------------------------------------------- AES */
static const uint8_t SBOX[256] = {
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16
};

static uint32_t sub_word(uint32_t w) {
    return ((uint32_t)SBOX[(w >> 24) & 0xFF] << 24) |
           ((uint32_t)SBOX[(w >> 16) & 0xFF] << 16) |
           ((uint32_t)SBOX[(w >> 8)  & 0xFF] << 8)  |
           ((uint32_t)SBOX[w & 0xFF]);
}
static uint8_t xtime(uint8_t x) { return (uint8_t)((x << 1) ^ ((x & 0x80) ? 0x1b : 0)); }

void mta_aes_init(mta_aes_ctx *ctx, const uint8_t *key, int key_bits) {
    int nk = key_bits / 32;
    ctx->nr = nk + 6;
    int total = 4 * (ctx->nr + 1);
    for (int i = 0; i < nk; i++) ctx->rk[i] = load_be32(key + 4 * i);
    uint8_t rcon = 1;
    for (int i = nk; i < total; i++) {
        uint32_t t = ctx->rk[i - 1];
        if (i % nk == 0) {
            t = sub_word(rotl32(t, 8)) ^ ((uint32_t)rcon << 24);
            rcon = xtime(rcon);
        } else if (nk > 6 && i % nk == 4) {
            t = sub_word(t);
        }
        ctx->rk[i] = ctx->rk[i - nk] ^ t;
    }
}

void mta_aes_encrypt_block(const mta_aes_ctx *ctx, const uint8_t in[16], uint8_t out[16]) {
    uint8_t s[16], t[16];
    for (int i = 0; i < 4; i++) {
        uint32_t k = ctx->rk[i];
        s[4*i+0] = in[4*i+0] ^ (uint8_t)(k >> 24);
        s[4*i+1] = in[4*i+1] ^ (uint8_t)(k >> 16);
        s[4*i+2] = in[4*i+2] ^ (uint8_t)(k >> 8);
        s[4*i+3] = in[4*i+3] ^ (uint8_t)(k);
    }
    for (int r = 1; r <= ctx->nr; r++) {
        for (int i = 0; i < 16; i++) t[i] = SBOX[s[i]];
        /* ShiftRows */
        s[0]=t[0];  s[1]=t[5];  s[2]=t[10]; s[3]=t[15];
        s[4]=t[4];  s[5]=t[9];  s[6]=t[14]; s[7]=t[3];
        s[8]=t[8];  s[9]=t[13]; s[10]=t[2]; s[11]=t[7];
        s[12]=t[12];s[13]=t[1]; s[14]=t[6]; s[15]=t[11];
        if (r < ctx->nr) {
            for (int c = 0; c < 4; c++) {
                uint8_t *col = s + 4 * c;
                uint8_t a0=col[0], a1=col[1], a2=col[2], a3=col[3];
                uint8_t xr = a0 ^ a1 ^ a2 ^ a3;
                col[0] ^= xr ^ xtime(a0 ^ a1);
                col[1] ^= xr ^ xtime(a1 ^ a2);
                col[2] ^= xr ^ xtime(a2 ^ a3);
                col[3] ^= xr ^ xtime(a3 ^ a0);
            }
        }
        for (int i = 0; i < 4; i++) {
            uint32_t k = ctx->rk[4 * r + i];
            s[4*i+0] ^= (uint8_t)(k >> 24);
            s[4*i+1] ^= (uint8_t)(k >> 16);
            s[4*i+2] ^= (uint8_t)(k >> 8);
            s[4*i+3] ^= (uint8_t)(k);
        }
    }
    mta_memcpy(out, s, 16);
}

void mta_aes256_ctr(const uint8_t key[32], const uint8_t iv[16],
                    const uint8_t *in, uint8_t *out, size_t len) {
    mta_aes_ctx ctx;
    mta_aes_init(&ctx, key, 256);
    uint8_t ctr[16], ks[16];
    mta_memcpy(ctr, iv, 16);
    size_t pos = 0;
    while (pos < len) {
        mta_aes_encrypt_block(&ctx, ctr, ks);
        size_t take = len - pos;
        if (take > 16) take = 16;
        for (size_t i = 0; i < take; i++) out[pos + i] = in[pos + i] ^ ks[i];
        pos += take;
        for (int i = 15; i >= 0; i--) { if (++ctr[i]) break; }
    }
}

/* ------------------------------------------------------------- AES-128-GCM */
/* 4-bit Shoup GHASH table (GF(2^128) mod x^128 + x^7 + x^2 + x + 1, reflected) */
static const uint16_t GHASH_R4[16] = {
    0x0000, 0x1C20, 0x3840, 0x2460, 0x7080, 0x6CA0, 0x48C0, 0x54E0,
    0xE100, 0xFD20, 0xD940, 0xC560, 0x9180, 0x8DA0, 0xA9C0, 0xB5E0
};

static void ghash_init(uint8_t tbl[16][16], const uint8_t h[16]) {
    mta_memset(tbl[0], 0, 16);
    mta_memcpy(tbl[8], h, 16);
    for (int i = 4; i >= 1; i >>= 1) {
        int lsb = tbl[i << 1][15] & 1;
        for (int j = 15; j > 0; j--)
            tbl[i][j] = (uint8_t)((tbl[i << 1][j] >> 1) | (tbl[i << 1][j - 1] << 7));
        tbl[i][0] = (uint8_t)(tbl[i << 1][0] >> 1);
        if (lsb) tbl[i][0] ^= 0xE1;
    }
    for (int i = 2; i < 16; i <<= 1) {
        for (int j = 1; j < i; j++) {
            for (int k = 0; k < 16; k++)
                tbl[i + j][k] = tbl[i][k] ^ tbl[j][k];
        }
    }
}

static void ghash_mul_tbl(uint8_t x[16], const uint8_t tbl[16][16]) {
    uint8_t z[16];
    mta_memset(z, 0, 16);
    for (int i = 15; i >= 0; i--) {
        uint8_t b = x[i];
        for (int k = 0; k < 2; k++) {
            uint8_t nib = (k == 0) ? (b & 0x0Fu) : (uint8_t)(b >> 4);
            uint8_t c = z[15] & 0x0Fu;
            for (int j = 15; j > 0; j--)
                z[j] = (uint8_t)((z[j] >> 4) | (z[j - 1] << 4));
            z[0] >>= 4;
            uint16_t r = GHASH_R4[c];
            z[0] ^= (uint8_t)(r >> 8);
            z[1] ^= (uint8_t)(r & 0xFFu);
            for (int j = 0; j < 16; j++) z[j] ^= tbl[nib][j];
        }
    }
    mta_memcpy(x, z, 16);
}

static void ghash_update(uint8_t y[16], const uint8_t tbl[16][16], const uint8_t *d, size_t len) {
    while (len > 0) {
        size_t take = (len > 16) ? 16 : len;
        for (size_t i = 0; i < take; i++) y[i] ^= d[i];
        ghash_mul_tbl(y, tbl);
        d += take; len -= take;
    }
}

static void aes_ctr32_xor(const mta_aes_ctx *ctx, const uint8_t j0[16],
                          const uint8_t *in, uint8_t *out, size_t len) {
    uint8_t cb[16], ks[16];
    mta_memcpy(cb, j0, 16);
    uint32_t c = load_be32(cb + 12) + 1;
    size_t pos = 0;
    while (pos < len) {
        store_be32(cb + 12, c++);
        mta_aes_encrypt_block(ctx, cb, ks);
        size_t take = len - pos;
        if (take > 16) take = 16;
        for (size_t i = 0; i < take; i++) out[pos + i] = in[pos + i] ^ ks[i];
        pos += take;
    }
}

static void gcm_compute_tag(const mta_aes_ctx *ctx, const uint8_t h[16],
                            const uint8_t j0[16],
                            const uint8_t *aad, size_t aad_len,
                            const uint8_t *ct, size_t ct_len,
                            uint8_t tag[16]) {
    uint8_t y[16], lens[16], s[16], tbl[16][16];
    ghash_init(tbl, h);
    mta_memset(y, 0, 16);
    ghash_update(y, tbl, aad, aad_len);
    ghash_update(y, tbl, ct, ct_len);
    uint64_t ab = (uint64_t)aad_len * 8, cb = (uint64_t)ct_len * 8;
    store_be32(lens + 0,  (uint32_t)(ab >> 32));
    store_be32(lens + 4,  (uint32_t)(ab));
    store_be32(lens + 8,  (uint32_t)(cb >> 32));
    store_be32(lens + 12, (uint32_t)(cb));
    ghash_update(y, tbl, lens, 16);
    mta_aes_encrypt_block(ctx, j0, s);
    for (int i = 0; i < 16; i++) tag[i] = y[i] ^ s[i];
}

void mta_aes128_gcm_encrypt(const uint8_t key[16], const uint8_t iv[12],
                            const uint8_t *aad, size_t aad_len,
                            const uint8_t *pt, uint8_t *ct, size_t len,
                            uint8_t tag[16]) {
    mta_aes_ctx ctx;
    mta_aes_init(&ctx, key, 128);
    uint8_t zero[16], h[16], j0[16];
    mta_memset(zero, 0, 16);
    mta_aes_encrypt_block(&ctx, zero, h);
    mta_memcpy(j0, iv, 12);
    store_be32(j0 + 12, 1);
    aes_ctr32_xor(&ctx, j0, pt, ct, len);
    gcm_compute_tag(&ctx, h, j0, aad, aad_len, ct, len, tag);
}

int mta_aes128_gcm_decrypt(const uint8_t key[16], const uint8_t iv[12],
                           const uint8_t *aad, size_t aad_len,
                           const uint8_t *ct, uint8_t *pt, size_t len,
                           const uint8_t tag[16]) {
    mta_aes_ctx ctx;
    mta_aes_init(&ctx, key, 128);
    uint8_t zero[16], h[16], j0[16], exp_tag[16];
    mta_memset(zero, 0, 16);
    mta_aes_encrypt_block(&ctx, zero, h);
    mta_memcpy(j0, iv, 12);
    store_be32(j0 + 12, 1);
    gcm_compute_tag(&ctx, h, j0, aad, aad_len, ct, len, exp_tag);
    uint8_t diff = 0;
    for (int i = 0; i < 16; i++) diff |= (uint8_t)(exp_tag[i] ^ tag[i]);
    if (diff) return -1;
    aes_ctr32_xor(&ctx, j0, ct, pt, len);
    return 0;
}

/* ----------------------------------------------------------- ECC P-256 */
/* Little-endian 8 x uint32_t limbs */
typedef struct { uint32_t d[8]; } fe;

static const fe P256_P = {{ 0xFFFFFFFFu,0xFFFFFFFFu,0xFFFFFFFFu,0x00000000u,
                            0x00000000u,0x00000000u,0x00000001u,0xFFFFFFFFu }};
static const fe P256_N = {{ 0xFC632551u,0xF3B9CAC2u,0xA7179E84u,0xBCE6FAADu,
                            0xFFFFFFFFu,0xFFFFFFFFu,0x00000000u,0xFFFFFFFFu }};
static const fe P256_GX = {{ 0xD898C296u,0xF4A13945u,0x2DEB33A0u,0x77037D81u,
                             0x63A440F2u,0xF8BCE6E5u,0xE12C4247u,0x6B17D1F2u }};
static const fe P256_GY = {{ 0x37BF51F5u,0xCBB64068u,0x6B315ECEu,0x2BCE3357u,
                             0x7C0F9E16u,0x8EE7EB4Au,0xFE1A7F9Bu,0x4FE342E2u }};

const uint8_t MTA_P256_SPKI_PREFIX[26] = {
    0x30,0x59, 0x30,0x13,
    0x06,0x07, 0x2a,0x86,0x48,0xce,0x3d,0x02,0x01,
    0x06,0x08, 0x2a,0x86,0x48,0xce,0x3d,0x03,0x01,0x07,
    0x03,0x42, 0x00
};

static void fe_from_be(fe *r, const uint8_t b[32]) {
    for (int i = 0; i < 8; i++) r->d[7 - i] = load_be32(b + 4 * i);
}
static void fe_to_be(uint8_t b[32], const fe *a) {
    for (int i = 0; i < 8; i++) store_be32(b + 4 * i, a->d[7 - i]);
}
static int fe_is_zero(const fe *a) {
    uint32_t v = 0;
    for (int i = 0; i < 8; i++) v |= a->d[i];
    return v == 0;
}
static int fe_cmp(const fe *a, const fe *b) {
    for (int i = 7; i >= 0; i--) {
        if (a->d[i] < b->d[i]) return -1;
        if (a->d[i] > b->d[i]) return 1;
    }
    return 0;
}
static uint32_t fe_add_raw(fe *r, const fe *a, const fe *b) {
    uint64_t c = 0;
    for (int i = 0; i < 8; i++) {
        uint64_t t = (uint64_t)a->d[i] + b->d[i] + c;
        r->d[i] = (uint32_t)t; c = t >> 32;
    }
    return (uint32_t)c;
}
static uint32_t fe_sub_raw(fe *r, const fe *a, const fe *b) {
    int64_t br = 0;
    for (int i = 0; i < 8; i++) {
        int64_t t = (int64_t)a->d[i] - b->d[i] - br;
        r->d[i] = (uint32_t)t; br = (t < 0) ? 1 : 0;
    }
    return (uint32_t)br;
}

static void mod_add(fe *r, const fe *a, const fe *b, const fe *m) {
    uint32_t c = fe_add_raw(r, a, b);
    fe t; uint32_t br = fe_sub_raw(&t, r, m);
    if (c || !br) *r = t;
}
static void mod_sub(fe *r, const fe *a, const fe *b, const fe *m) {
    uint32_t br = fe_sub_raw(r, a, b);
    if (br) fe_add_raw(r, r, m);
}

/* Generic 256-bit mod mul using binary shift-and-add (simple, tiny, 100% portable) */
static void mod_mul(fe *r, const fe *a, const fe *b, const fe *m) {
    fe acc; mta_memset(&acc, 0, sizeof(acc));
    for (int i = 255; i >= 0; i--) {
        mod_add(&acc, &acc, &acc, m);
        if ((b->d[i >> 5] >> (i & 31)) & 1u)
            mod_add(&acc, &acc, a, m);
    }
    *r = acc;
}

static void mod_pow(fe *r, const fe *a, const fe *e, const fe *m) {
    fe res; mta_memset(&res, 0, sizeof(res)); res.d[0] = 1;
    fe base = *a;
    for (int i = 0; i < 256; i++) {
        if ((e->d[i >> 5] >> (i & 31)) & 1u)
            mod_mul(&res, &res, &base, m);
        mod_mul(&base, &base, &base, m);
    }
    *r = res;
}

static void mod_inv(fe *r, const fe *a, const fe *m) {
    fe e = *m;
    fe two; mta_memset(&two, 0, sizeof(two)); two.d[0] = 2;
    fe_sub_raw(&e, &e, &two);
    mod_pow(r, a, &e, m);
}

static void fp_mul(fe *r, const fe *a, const fe *b) {
    uint32_t c[16];
    for (int i = 0; i < 16; i++) c[i] = 0;
    for (int i = 0; i < 8; i++) {
        uint64_t carry = 0, ai = a->d[i];
        for (int j = 0; j < 8; j++) {
            uint64_t t = (uint64_t)c[i + j] + ai * b->d[j] + carry;
            c[i + j] = (uint32_t)t;
            carry = t >> 32;
        }
        c[i + 8] = (uint32_t)carry;
    }

    int64_t c0=c[0], c1=c[1], c2=c[2], c3=c[3], c4=c[4], c5=c[5], c6=c[6], c7=c[7];
    int64_t c8=c[8], c9=c[9], c10=c[10], c11=c[11], c12=c[12], c13=c[13], c14=c[14], c15=c[15];
    int64_t acc[8];
    acc[0] = c0 + c8 + c9 - c11 - c12 - c13 - c14;
    acc[1] = c1 + c9 + c10 - c12 - c13 - c14 - c15;
    acc[2] = c2 + c10 + c11 - c13 - c14 - c15;
    acc[3] = c3 + 2*c11 + 2*c12 + c13 - c15 - c8 - c9;
    acc[4] = c4 + 2*c12 + 2*c13 + c14 - c9 - c10;
    acc[5] = c5 + 2*c13 + 2*c14 + c15 - c10 - c11;
    acc[6] = c6 + c13 + 3*c14 + 2*c15 - c8 - c9;
    acc[7] = c7 + c8 + 3*c15 - c10 - c11 - c12 - c13;

    int64_t carry = 0;
    for (int i = 0; i < 8; i++) {
        acc[i] += carry;
        r->d[i] = (uint32_t)acc[i];
        carry = acc[i] >> 32;
    }
    while (carry > 0) {
        carry -= (int64_t)fe_sub_raw(r, r, &P256_P);
    }
    while (carry < 0) {
        carry += (int64_t)fe_add_raw(r, r, &P256_P);
    }
    if (fe_cmp(r, &P256_P) >= 0) {
        fe_sub_raw(r, r, &P256_P);
    }
}

static void fp_sqr(fe *r, const fe *a) { fp_mul(r, a, a); }

static void fp_inv(fe *r, const fe *a) {
    fe e = P256_P;
    fe two; mta_memset(&two, 0, sizeof(two)); two.d[0] = 2;
    fe_sub_raw(&e, &e, &two);
    fe res; mta_memset(&res, 0, sizeof(res)); res.d[0] = 1;
    fe base = *a;
    for (int i = 0; i < 256; i++) {
        if ((e.d[i >> 5] >> (i & 31)) & 1u)
            fp_mul(&res, &res, &base);
        fp_mul(&base, &base, &base);
    }
    *r = res;
}

#define fp_add(r,a,b) mod_add((r),(a),(b),&P256_P)
#define fp_sub(r,a,b) mod_sub((r),(a),(b),&P256_P)

typedef struct { fe x, y, z; } jpt;

static void jpt_double(jpt *r, const jpt *p) {
    if (fe_is_zero(&p->z) || fe_is_zero(&p->y)) {
        mta_memset(r, 0, sizeof(*r)); return;
    }
    fe s, m, x3, y3, z3, t1, t2;
    fp_sqr(&t1, &p->z);             /* Z^2 */
    fp_sub(&t2, &p->x, &t1);        /* X - Z^2 */
    fp_add(&t1, &p->x, &t1);        /* X + Z^2 */
    fp_mul(&m, &t1, &t2);
    fp_add(&t1, &m, &m);
    fp_add(&m, &t1, &m);            /* M = 3*(X-Z^2)*(X+Z^2) */

    fp_sqr(&t1, &p->y);             /* Y^2 */
    fp_mul(&s, &p->x, &t1);         /* X*Y^2 */
    fp_add(&s, &s, &s);
    fp_add(&s, &s, &s);             /* S = 4*X*Y^2 */

    fp_sqr(&x3, &m);
    fp_add(&t2, &s, &s);
    fp_sub(&x3, &x3, &t2);          /* X3 = M^2 - 2*S */

    fp_sqr(&t2, &t1);               /* Y^4 */
    fp_add(&t2, &t2, &t2);
    fp_add(&t2, &t2, &t2);
    fp_add(&t2, &t2, &t2);          /* 8*Y^4 */
    fp_sub(&t1, &s, &x3);
    fp_mul(&y3, &m, &t1);
    fp_sub(&y3, &y3, &t2);          /* Y3 = M*(S - X3) - 8*Y^4 */

    fp_mul(&z3, &p->y, &p->z);
    fp_add(&z3, &z3, &z3);          /* Z3 = 2*Y*Z */
    r->x = x3; r->y = y3; r->z = z3;
}

static void jpt_add(jpt *r, const jpt *p, const jpt *q) {
    if (fe_is_zero(&p->z)) { *r = *q; return; }
    if (fe_is_zero(&q->z)) { *r = *p; return; }
    fe z1z1, z2z2, u1, u2, s1, s2, h, hh, hhh, rr, v, x3, y3, z3, t;
    fp_sqr(&z1z1, &p->z);
    fp_sqr(&z2z2, &q->z);
    fp_mul(&u1, &p->x, &z2z2);
    fp_mul(&u2, &q->x, &z1z1);
    fp_mul(&t, &q->z, &z2z2);
    fp_mul(&s1, &p->y, &t);
    fp_mul(&t, &p->z, &z1z1);
    fp_mul(&s2, &q->y, &t);

    if (fe_cmp(&u1, &u2) == 0) {
        if (fe_cmp(&s1, &s2) == 0) jpt_double(r, p);
        else mta_memset(r, 0, sizeof(*r));
        return;
    }
    fp_sub(&h, &u2, &u1);
    fp_sub(&rr, &s2, &s1);
    fp_sqr(&hh, &h);
    fp_mul(&hhh, &h, &hh);
    fp_mul(&v, &u1, &hh);

    fp_sqr(&x3, &rr);
    fp_sub(&x3, &x3, &hhh);
    fp_add(&t, &v, &v);
    fp_sub(&x3, &x3, &t);

    fp_sub(&t, &v, &x3);
    fp_mul(&y3, &rr, &t);
    fp_mul(&t, &s1, &hhh);
    fp_sub(&y3, &y3, &t);

    fp_mul(&t, &p->z, &q->z);
    fp_mul(&z3, &t, &h);
    r->x = x3; r->y = y3; r->z = z3;
}

static int jpt_mul_affine(fe *ox, fe *oy, const fe *k, const fe *px, const fe *py) {
    jpt res, base;
    mta_memset(&res, 0, sizeof(res));
    base.x = *px; base.y = *py;
    mta_memset(&base.z, 0, sizeof(fe)); base.z.d[0] = 1;
    for (int i = 255; i >= 0; i--) {
        jpt_double(&res, &res);
        if ((k->d[i >> 5] >> (i & 31)) & 1u)
            jpt_add(&res, &res, &base);
    }
    if (fe_is_zero(&res.z)) return -1;
    fe zi, zi2, zi3;
    fp_inv(&zi, &res.z);
    fp_sqr(&zi2, &zi);
    fp_mul(&zi3, &zi2, &zi);
    fp_mul(ox, &res.x, &zi2);
    fp_mul(oy, &res.y, &zi3);
    return 0;
}

static int p256_rand_scalar(mta_rng_ctx *rng, fe *k, uint8_t out[32]) {
    uint8_t buf[32];
    for (int tries = 0; tries < 64; tries++) {
        mta_rng_bytes(rng, buf, 32);
        fe_from_be(k, buf);
        if (!fe_is_zero(k) && fe_cmp(k, &P256_N) < 0) {
            if (out) mta_memcpy(out, buf, 32);
            return 0;
        }
    }
    return -1;
}

int mta_p256_pub_from_priv(const uint8_t priv[32], uint8_t pub65[65]) {
    fe k, x, y;
    fe_from_be(&k, priv);
    if (fe_is_zero(&k) || fe_cmp(&k, &P256_N) >= 0) return -1;
    if (jpt_mul_affine(&x, &y, &k, &P256_GX, &P256_GY) != 0) return -1;
    pub65[0] = 0x04;
    fe_to_be(pub65 + 1, &x);
    fe_to_be(pub65 + 33, &y);
    return 0;
}

int mta_p256_keygen(mta_rng_ctx *rng, uint8_t priv[32], uint8_t pub65[65]) {
    fe k;
    if (p256_rand_scalar(rng, &k, priv) != 0) return -1;
    return mta_p256_pub_from_priv(priv, pub65);
}

int mta_p256_ecdh(const uint8_t priv[32], const uint8_t peer_pub65[65], uint8_t secret[32]) {
    if (peer_pub65[0] != 0x04) return -1;
    fe k, px, py, ox, oy;
    fe_from_be(&k, priv);
    fe_from_be(&px, peer_pub65 + 1);
    fe_from_be(&py, peer_pub65 + 33);
    if (fe_is_zero(&k) || fe_cmp(&k, &P256_N) >= 0) return -1;
    if (fe_cmp(&px, &P256_P) >= 0 || fe_cmp(&py, &P256_P) >= 0) return -1;
    if (jpt_mul_affine(&ox, &oy, &k, &px, &py) != 0) return -1;
    fe_to_be(secret, &ox);
    return 0;
}

static size_t der_encode_int(const uint8_t b[32], uint8_t *out) {
    size_t i = 0;
    while (i < 31 && b[i] == 0) i++;
    int need_zero = (b[i] & 0x80) ? 1 : 0;
    size_t len = (32 - i) + (size_t)need_zero;
    out[0] = 0x02;
    out[1] = (uint8_t)len;
    size_t p = 2;
    if (need_zero) out[p++] = 0x00;
    mta_memcpy(out + p, b + i, 32 - i);
    return p + (32 - i);
}

int mta_p256_ecdsa_sign_der(mta_rng_ctx *rng, const uint8_t priv[32],
                            const uint8_t hash[32], uint8_t *der, size_t *der_len) {
    fe d, z, k, rx, ry, r, s, ki, t;
    fe_from_be(&d, priv);
    fe_from_be(&z, hash);
    if (fe_cmp(&z, &P256_N) >= 0) fe_sub_raw(&z, &z, &P256_N);
    for (int tries = 0; tries < 64; tries++) {
        if (p256_rand_scalar(rng, &k, NULL) != 0) return -1;
        if (jpt_mul_affine(&rx, &ry, &k, &P256_GX, &P256_GY) != 0) continue;
        r = rx;
        if (fe_cmp(&r, &P256_N) >= 0) fe_sub_raw(&r, &r, &P256_N);
        if (fe_is_zero(&r)) continue;
        mod_inv(&ki, &k, &P256_N);
        mod_mul(&t, &r, &d, &P256_N);
        mod_add(&t, &t, &z, &P256_N);
        mod_mul(&s, &ki, &t, &P256_N);
        if (fe_is_zero(&s)) continue;
        /* DER encode SEQUENCE { INTEGER r, INTEGER s } */
        uint8_t rb[32], sb[32], tmp[80];
        fe_to_be(rb, &r);
        fe_to_be(sb, &s);
        size_t rl = der_encode_int(rb, tmp);
        size_t sl = der_encode_int(sb, tmp + rl);
        der[0] = 0x30;
        der[1] = (uint8_t)(rl + sl);
        mta_memcpy(der + 2, tmp, rl + sl);
        *der_len = 2 + rl + sl;
        return 0;
    }
    return -1;
}

void mta_p256_spki_encode(const uint8_t pub65[65], uint8_t der[91]) {
    mta_memcpy(der, MTA_P256_SPKI_PREFIX, 26);
    mta_memcpy(der + 26, pub65, 65);
}

int mta_p256_spki_decode(const uint8_t *der, size_t der_len, uint8_t pub65[65]) {
    if (der_len == 91 && mta_memcmp(der, MTA_P256_SPKI_PREFIX, 26) == 0 && der[26] == 0x04) {
        mta_memcpy(pub65, der + 26, 65);
        return 0;
    }
    /* Fallback: locate BIT STRING 0x03 0x42 0x00 0x04 */
    for (size_t i = 0; i + 68 <= der_len; i++) {
        if (der[i] == 0x03 && der[i+1] == 0x42 && der[i+2] == 0x00 && der[i+3] == 0x04) {
            mta_memcpy(pub65, der + i + 3, 65);
            return 0;
        }
    }
    return -1;
}
