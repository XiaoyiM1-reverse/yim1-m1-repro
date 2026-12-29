#include "mta_proto.h"

/* ----------------------------------------------------- small string/fmt helpers */
static int append_str(char *dst, size_t cap, size_t *pos, const char *s) {
    while (*s) {
        if (*pos + 1 >= cap) return -1;
        dst[(*pos)++] = *s++;
    }
    dst[*pos] = 0;
    return 0;
}

static int append_ch(char *dst, size_t cap, size_t *pos, char c) {
    if (*pos + 1 >= cap) return -1;
    dst[(*pos)++] = c;
    dst[*pos] = 0;
    return 0;
}

static int append_u32(char *dst, size_t cap, size_t *pos, uint32_t v) {
    char tmp[12]; int n = 0;
    if (!v) return append_ch(dst, cap, pos, '0');
    while (v) { tmp[n++] = (char)('0' + (v % 10)); v /= 10; }
    while (n > 0) { if (append_ch(dst, cap, pos, tmp[--n]) < 0) return -1; }
    return 0;
}

static void put_le16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static void put_le32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

static const char *find_substr(const char *hay, const char *needle) {
    size_t nl = mta_strlen(needle);
    if (!nl) return hay;
    for (; *hay; hay++) {
        if (*hay == needle[0] && mta_strncmp(hay, needle, nl) == 0)
            return hay;
    }
    return NULL;
}

static char to_lower(char c) { return (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c; }

static const char *find_substr_ci(const char *hay, const char *needle) {
    size_t nl = mta_strlen(needle);
    if (!nl) return hay;
    for (; *hay; hay++) {
        size_t i = 0;
        while (i < nl && hay[i] && to_lower(hay[i]) == to_lower(needle[i])) i++;
        if (i == nl) return hay;
    }
    return NULL;
}

/* ----------------------------------------------------------- JSON helpers */
static const char *json_find_value(const char *json, const char *key) {
    char pat[48];
    size_t p = 0;
    if (append_ch(pat, sizeof(pat), &p, '"') < 0) return NULL;
    if (append_str(pat, sizeof(pat), &p, key) < 0) return NULL;
    if (append_ch(pat, sizeof(pat), &p, '"') < 0) return NULL;
    const char *k = find_substr(json, pat);
    if (!k) return NULL;
    k += p;
    while (*k == ' ' || *k == '\t' || *k == '\r' || *k == '\n') k++;
    if (*k != ':') return NULL;
    k++;
    while (*k == ' ' || *k == '\t' || *k == '\r' || *k == '\n') k++;
    return k;
}

int mta_json_get_str(const char *json, const char *key, char *out, size_t cap) {
    if (!json || !cap) return -1;
    const char *v = json_find_value(json, key);
    if (!v || *v != '"') return -1;
    v++;
    size_t i = 0;
    while (*v && *v != '"' && i + 1 < cap) {
        if (*v == '\\' && v[1]) { v++; }
        out[i++] = *v++;
    }
    out[i] = 0;
    return (*v == '"') ? (int)i : -1;
}

int mta_json_get_int(const char *json, const char *key, int *out) {
    if (!json || !out) return -1;
    const char *v = json_find_value(json, key);
    if (!v) return -1;
    int neg = 0, val = 0, got = 0;
    if (*v == '-') { neg = 1; v++; }
    while (*v >= '0' && *v <= '9') { val = val * 10 + (*v - '0'); v++; got = 1; }
    if (!got) return -1;
    *out = neg ? -val : val;
    return 0;
}

/* ----------------------------------------------------- BLE DeviceInfo / P2pInfo */
int mta_parse_device_info(const char *json, size_t len, mta_device_info *out) {
    (void)len;
    mta_memset(out, 0, sizeof(*out));
    const char *start = json;
    while (*start && *start != '{') start++;
    if (*start != '{') return -1;
    mta_json_get_int(start, "state", &out->state);
    if (mta_json_get_str(start, "mac", out->mac, sizeof(out->mac)) < 0) return -1;
    if (mta_json_get_str(start, "key", out->key_b64, sizeof(out->key_b64)) > 0)
        out->has_key = 1;
    return 0;
}

static int encrypt_field_b64(const uint8_t key[32], const char *plain, char *out, size_t cap) {
    uint8_t ct[128];
    size_t len = mta_strlen(plain);
    if (len > sizeof(ct)) return -1;
    mta_aes256_ctr(key, (const uint8_t *)MTA_AES_IV, (const uint8_t *)plain, ct, len);
    return (int)mta_b64_encode(ct, len, out, cap);
}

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
                       char *out_json, size_t out_cap) {
    char ssid_f[192], psk_f[192], mac_f[192], my_key_b64[160];
    int encrypted = 0;

    if (peer && peer->has_key) {
        uint8_t peer_spki[160], peer_pub[65], my_priv[32], my_pub[65], my_spki[91], secret[32];
        int spki_len = mta_b64_decode(peer->key_b64, mta_strlen(peer->key_b64), peer_spki, sizeof(peer_spki));
        if (spki_len < 0) return -1;
        if (mta_p256_spki_decode(peer_spki, (size_t)spki_len, peer_pub) != 0) return -2;
        /* Avoid leading 0x00 shared secret byte (Android Java TlsPremasterSecret strips leading zero) */
        int ecdh_ok = 0;
        for (int attempt = 0; attempt < 8; attempt++) {
            if (mta_p256_keygen(rng, my_priv, my_pub) != 0) return -3;
            if (mta_p256_ecdh(my_priv, peer_pub, secret) != 0) return -4;
            ecdh_ok = 1;
            if (secret[0] != 0) break;
        }
        if (!ecdh_ok) return -4;
        mta_p256_spki_encode(my_pub, my_spki);
        mta_b64_encode(my_spki, sizeof(my_spki), my_key_b64, sizeof(my_key_b64));
        if (encrypt_field_b64(secret, ssid, ssid_f, sizeof(ssid_f)) < 0) return -5;
        if (encrypt_field_b64(secret, psk, psk_f, sizeof(psk_f)) < 0) return -5;
        if (encrypt_field_b64(secret, mac, mac_f, sizeof(mac_f)) < 0) return -5;
        encrypted = 1;
    } else {
        mta_strcopy(ssid_f, ssid, sizeof(ssid_f));
        mta_strcopy(psk_f, psk, sizeof(psk_f));
        mta_strcopy(mac_f, mac, sizeof(mac_f));
    }

    size_t p = 0;
    out_json[0] = 0;
    append_str(out_json, out_cap, &p, "{\"id\":\"");
    append_str(out_json, out_cap, &p, id_hex);
    append_str(out_json, out_cap, &p, "\",\"ssid\":\"");
    append_str(out_json, out_cap, &p, ssid_f);
    append_str(out_json, out_cap, &p, "\",\"psk\":\"");
    append_str(out_json, out_cap, &p, psk_f);
    append_str(out_json, out_cap, &p, "\",\"mac\":\"");
    append_str(out_json, out_cap, &p, mac_f);
    append_str(out_json, out_cap, &p, "\",\"port\":");
    append_u32(out_json, out_cap, &p, port);
    if (freq_mhz > 0u) {
        append_str(out_json, out_cap, &p, ",\"freq\":");
        append_u32(out_json, out_cap, &p, freq_mhz);
    }
    if (dev_name && dev_name[0]) {
        append_str(out_json, out_cap, &p, ",\"name\":\"");
        append_str(out_json, out_cap, &p, dev_name);
        append_str(out_json, out_cap, &p, "\"");
    }
    if (file_count > 0u) {
        append_str(out_json, out_cap, &p, ",\"count\":");
        append_u32(out_json, out_cap, &p, file_count);
    }
    if (encrypted) {
        append_str(out_json, out_cap, &p, ",\"key\":\"");
        append_str(out_json, out_cap, &p, my_key_b64);
        append_str(out_json, out_cap, &p, "\"");
    }
    if (append_str(out_json, out_cap, &p, "}") < 0) return -6;
    return (int)p;
}

/* ----------------------------------------------------- HTTP / WebSocket */
int mta_http_read_headers(mta_tls_conn *tls, char *buf, int cap) {
    int n = 0;
    while (n + 1 < cap) {
        int r = mta_tls_read(tls, (uint8_t *)buf + n, 1);
        if (r <= 0) return -1;
        n++;
        buf[n] = 0;
        if (n >= 4 && buf[n-4] == '\r' && buf[n-3] == '\n' && buf[n-2] == '\r' && buf[n-1] == '\n')
            return n;
    }
    return -1;
}

int mta_ws_accept(mta_tls_conn *tls, const char *http_req) {
    const char *k = find_substr_ci(http_req, "sec-websocket-key:");
    if (!k) return -1;
    k += 18;
    while (*k == ' ' || *k == '\t') k++;
    char ws_key[96];
    size_t kl = 0;
    while (*k && *k != '\r' && *k != '\n' && *k != ' ' && kl + 1 < sizeof(ws_key))
        ws_key[kl++] = *k++;
    ws_key[kl] = 0;

    static const char GUID[] = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
    char cat[160];
    size_t cp = 0;
    cat[0] = 0;
    append_str(cat, sizeof(cat), &cp, ws_key);
    append_str(cat, sizeof(cat), &cp, GUID);
    uint8_t sha[20];
    mta_sha1((const uint8_t *)cat, cp, sha);
    char accept[64];
    mta_b64_encode(sha, 20, accept, sizeof(accept));

    char resp[256];
    size_t rp = 0;
    resp[0] = 0;
    append_str(resp, sizeof(resp), &rp,
               "HTTP/1.1 101 Switching Protocols\r\n"
               "Upgrade: websocket\r\n"
               "Connection: Upgrade\r\n"
               "Sec-WebSocket-Accept: ");
    append_str(resp, sizeof(resp), &rp, accept);
    append_str(resp, sizeof(resp), &rp, "\r\n\r\n");
    return mta_tls_write(tls, (const uint8_t *)resp, (int)rp) < 0 ? -1 : 0;
}

static int ws_send_frame(mta_tls_conn *tls, uint8_t opcode, const uint8_t *data, size_t len) {
    uint8_t hdr[10];
    size_t hlen = 0;
    hdr[hlen++] = (uint8_t)(0x80 | (opcode & 0x0F));
    if (len < 126) {
        hdr[hlen++] = (uint8_t)len;
    } else if (len <= 0xFFFF) {
        hdr[hlen++] = 126;
        hdr[hlen++] = (uint8_t)(len >> 8);
        hdr[hlen++] = (uint8_t)len;
    } else {
        return -1;
    }
    if (mta_tls_write(tls, hdr, (int)hlen) < 0) return -1;
    if (len > 0 && mta_tls_write(tls, data, (int)len) < 0) return -1;
    return 0;
}

int mta_ws_send_text(mta_tls_conn *tls, const char *text, size_t len) {
    return ws_send_frame(tls, 0x01, (const uint8_t *)text, len);
}

static int tls_read_exact(mta_tls_conn *tls, uint8_t *buf, size_t len) {
    size_t got = 0;
    while (got < len) {
        int r = mta_tls_read(tls, buf + got, (int)(len - got));
        if (r <= 0) return -1;
        got += (size_t)r;
    }
    return 0;
}

int mta_ws_recv_text(mta_tls_conn *tls, char *buf, size_t cap, int *is_close) {
    if (is_close) *is_close = 0;
    for (;;) {
        uint8_t h[2];
        if (tls_read_exact(tls, h, 2) < 0) return -1;
        uint8_t opcode = h[0] & 0x0F;
        int masked = (h[1] & 0x80) != 0;
        size_t len = h[1] & 0x7F;
        if (len == 126) {
            uint8_t ex[2];
            if (tls_read_exact(tls, ex, 2) < 0) return -1;
            len = ((size_t)ex[0] << 8) | ex[1];
        } else if (len == 127) {
            return -1;
        }
        uint8_t mask[4] = {0,0,0,0};
        if (masked && tls_read_exact(tls, mask, 4) < 0) return -1;
        if (len + 1 > cap) return -1;
        if (len > 0 && tls_read_exact(tls, (uint8_t *)buf, len) < 0) return -1;
        if (masked) {
            for (size_t i = 0; i < len; i++) buf[i] ^= mask[i & 3];
        }
        buf[len] = 0;
        if (opcode == 0x08) { /* Close */
            if (is_close) *is_close = 1;
            return 0;
        }
        if (opcode == 0x09) { /* Ping -> Pong */
            ws_send_frame(tls, 0x0A, (const uint8_t *)buf, len);
            continue;
        }
        if (opcode == 0x0A) continue; /* Pong */
        return (int)len;
    }
}

/* ----------------------------------------------------- MTA WS messages */
int mta_fmt_version_negotiation(int msg_id, int version, char *out, size_t cap) {
    size_t p = 0; out[0] = 0;
    append_str(out, cap, &p, "action:");
    append_u32(out, cap, &p, (uint32_t)msg_id);
    append_str(out, cap, &p, ":versionNegotiation?{\"version\":");
    append_u32(out, cap, &p, (uint32_t)version);
    append_str(out, cap, &p, ",\"versions\":[");
    append_u32(out, cap, &p, (uint32_t)version);
    append_str(out, cap, &p, "]}");
    return (int)p;
}

int mta_fmt_send_request(int msg_id,
                         const char *task_id,
                         const char *sender_id,
                         const char *sender_name,
                         const mta_file_item *files, int file_count,
                         char *out, size_t cap) {
    uint32_t total = 0;
    for (int i = 0; i < file_count; i++) total += files[i].size;
    const char *fname = (file_count > 0) ? files[0].name : "";
    const char *mime = (file_count == 1) ? files[0].mime : "*/*";
    /* strip leading "0/" prefix for display name */
    const char *disp = fname;
    for (const char *q = fname; *q; q++) if (*q == '/') disp = q + 1;

    size_t p = 0; out[0] = 0;
    append_str(out, cap, &p, "action:");
    append_u32(out, cap, &p, (uint32_t)msg_id);
    append_str(out, cap, &p, ":sendRequest?{\"taskId\":\"");
    append_str(out, cap, &p, task_id);
    append_str(out, cap, &p, "\",\"id\":\"");
    append_str(out, cap, &p, task_id);
    append_str(out, cap, &p, "\",\"senderId\":\"");
    append_str(out, cap, &p, sender_id);
    append_str(out, cap, &p, "\",\"senderName\":\"");
    append_str(out, cap, &p, sender_name);
    append_str(out, cap, &p, "\",\"fileName\":\"");
    append_str(out, cap, &p, disp);
    append_str(out, cap, &p, "\",\"mimeType\":\"");
    append_str(out, cap, &p, mime);
    append_str(out, cap, &p, "\",\"fileCount\":");
    append_u32(out, cap, &p, (uint32_t)file_count);
    append_str(out, cap, &p, ",\"totalSize\":");
    append_u32(out, cap, &p, total);
    append_str(out, cap, &p, "}");
    return (int)p;
}

int mta_fmt_status_ack(int msg_id, char *out, size_t cap) {
    size_t p = 0; out[0] = 0;
    append_str(out, cap, &p, "ack:");
    append_u32(out, cap, &p, (uint32_t)msg_id);
    append_str(out, cap, &p, ":status");
    return (int)p;
}

int mta_ws_parse_msg(const char *text,
                     char *type, size_t type_cap,
                     int *msg_id,
                     char *name, size_t name_cap,
                     const char **json_out) {
    const char *p = text;
    size_t i = 0;
    while (*p && *p != ':' && i + 1 < type_cap) type[i++] = *p++;
    type[i] = 0;
    if (*p != ':') return -1;
    p++;
    int id = 0, got = 0;
    while (*p >= '0' && *p <= '9') { id = id * 10 + (*p - '0'); p++; got = 1; }
    if (!got || *p != ':') return -1;
    *msg_id = id;
    p++;
    i = 0;
    while (*p && *p != '?' && i + 1 < name_cap) name[i++] = *p++;
    name[i] = 0;
    if (*p == '?') *json_out = p + 1;
    else *json_out = NULL;
    return 0;
}

/* ------------------------------------------- Standard STORED ZIP (flags=0x0000) */
int mta_http_send_zip(mta_tls_conn *tls,
                      mta_file_item *files, int file_count,
                      void *file_ctx, mta_file_read_fn read_fn,
                      mta_progress_fn progress_fn,
                      uint8_t *scratch, int scratch_size) {
    /* Pass 1: compute exact CRC32 and Content-Length for Android ZipInputStream compatibility */
    uint32_t total_bytes = 0, total_zip = 22u;
    for (int i = 0; i < file_count; i++) {
        uint16_t nlen = (uint16_t)mta_strlen(files[i].name);
        uint32_t crc = 0xFFFFFFFFu;
        uint32_t pos = 0;
        while (pos < files[i].size) {
            uint32_t rem = files[i].size - pos;
            int ask = (rem > (uint32_t)scratch_size) ? scratch_size : (int)rem;
            int got = read_fn(file_ctx, i, pos, scratch, ask);
            if (got <= 0) return -2;
            crc = mta_crc32_update(crc, scratch, (size_t)got);
            pos += (uint32_t)got;
        }
        files[i].crc32 = mta_crc32_final(crc);
        total_bytes += files[i].size;
        total_zip += (30u + nlen + files[i].size) + (46u + nlen);
    }

    char hdr[160];
    size_t hp = 0;
    hdr[0] = 0;
    append_str(hdr, sizeof(hdr), &hp,
               "HTTP/1.1 200 OK\r\n"
               "Content-Type: application/zip\r\n"
               "Content-Length: ");
    append_u32(hdr, sizeof(hdr), &hp, total_zip);
    append_str(hdr, sizeof(hdr), &hp, "\r\nConnection: close\r\n\r\n");
    if (mta_tls_write(tls, (const uint8_t *)hdr, (int)hp) < 0)
        return -1;

    /* Pass 2: stream Local File Header (flags=0x0000, CRC32 & size filled) + raw file bytes */
    uint32_t sent_bytes = 0;
    uint32_t zip_off = 0;
    for (int i = 0; i < file_count; i++) {
        uint16_t nlen = (uint16_t)mta_strlen(files[i].name);
        uint8_t lfh[30];
        mta_memset(lfh, 0, sizeof(lfh));
        put_le32(lfh + 0,  0x04034B50u); /* Local file header */
        put_le16(lfh + 4,  20);          /* version needed 2.0 */
        put_le16(lfh + 6,  0x0000);      /* NO data descriptor (required by Android ZipInputStream for STORED) */
        put_le16(lfh + 8,  0);           /* method = STORED */
        put_le32(lfh + 14, files[i].crc32);
        put_le32(lfh + 18, files[i].size);
        put_le32(lfh + 22, files[i].size);
        put_le16(lfh + 26, nlen);
        files[i].local_off = zip_off;
        if (mta_tls_write(tls, lfh, 30) < 0) return -1;
        if (mta_tls_write(tls, (const uint8_t *)files[i].name, nlen) < 0) return -1;
        zip_off += 30u + nlen;

        uint32_t pos = 0;
        while (pos < files[i].size) {
            uint32_t rem = files[i].size - pos;
            int ask = (rem > (uint32_t)scratch_size) ? scratch_size : (int)rem;
            int got = read_fn(file_ctx, i, pos, scratch, ask);
            if (got <= 0) return -2;
            if (mta_tls_write(tls, scratch, got) < 0) return -3;
            pos += (uint32_t)got;
            sent_bytes += (uint32_t)got;
            if (progress_fn) progress_fn(file_ctx, sent_bytes, total_bytes);
        }
        zip_off += files[i].size;
    }

    /* Central directory */
    uint32_t cd_off = zip_off;
    uint32_t cd_size = 0;
    for (int i = 0; i < file_count; i++) {
        uint16_t nlen = (uint16_t)mta_strlen(files[i].name);
        uint8_t cdh[46];
        mta_memset(cdh, 0, sizeof(cdh));
        put_le32(cdh + 0,  0x02014B50u); /* Central directory header */
        put_le16(cdh + 4,  20);
        put_le16(cdh + 6,  20);
        put_le16(cdh + 8,  0x0000);
        put_le16(cdh + 10, 0);
        put_le32(cdh + 16, files[i].crc32);
        put_le32(cdh + 20, files[i].size);
        put_le32(cdh + 24, files[i].size);
        put_le16(cdh + 28, nlen);
        put_le32(cdh + 42, files[i].local_off);
        if (mta_tls_write(tls, cdh, 46) < 0) return -1;
        if (mta_tls_write(tls, (const uint8_t *)files[i].name, nlen) < 0) return -1;
        cd_size += 46u + nlen;
    }

    /* End of central directory */
    uint8_t eocd[22];
    mta_memset(eocd, 0, sizeof(eocd));
    put_le32(eocd + 0,  0x06054B50u);
    put_le16(eocd + 8,  (uint16_t)file_count);
    put_le16(eocd + 10, (uint16_t)file_count);
    put_le32(eocd + 12, cd_size);
    put_le32(eocd + 16, cd_off);
    if (mta_tls_write(tls, eocd, 22) < 0) return -1;
    return 0;
}
