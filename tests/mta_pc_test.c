#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>

#include "../src/mta/mta_crypto.h"
#include "../src/mta/mta_tls.h"
#include "../src/mta/mta_proto.h"

#pragma comment(lib, "ws2_32.lib")

static int sock_read(void *ctx, uint8_t *buf, int len) {
    SOCKET s = *(SOCKET *)ctx;
    return recv(s, (char *)buf, len, 0);
}
static int sock_write(void *ctx, const uint8_t *buf, int len) {
    SOCKET s = *(SOCKET *)ctx;
    return send(s, (const char *)buf, len, 0);
}

static mta_file_item g_files[2];
static uint8_t *g_fdata[2];

static int mem_file_read(void *ctx, int idx, uint32_t off, uint8_t *buf, int len) {
    (void)ctx;
    if (idx < 0 || idx >= 2) return -1;
    if (off >= g_files[idx].size) return 0;
    uint32_t rem = g_files[idx].size - off;
    if ((uint32_t)len > rem) len = (int)rem;
    memcpy(buf, g_fdata[idx] + off, (size_t)len);
    return len;
}

typedef struct {
    SOCKET cli;
    mta_rng_ctx rng;
} conn_arg;

static DWORD WINAPI handle_client(LPVOID lp) {
    conn_arg *a = (conn_arg *)lp;
    mta_tls_conn *tls = (mta_tls_conn *)calloc(1, sizeof(mta_tls_conn));
    int rc = mta_tls_accept(tls, &a->cli, sock_read, sock_write, &a->rng);
    if (rc != 0) {
        fprintf(stderr, "tls_accept failed: %d\n", rc);
        goto done;
    }

    char hdr[1024];
    int hlen = mta_http_read_headers(tls, hdr, sizeof(hdr));
    if (hlen < 0) { fprintf(stderr, "read_headers failed\n"); goto done; }

    if (strstr(hdr, "GET /websocket ") != NULL) {
        if (mta_ws_accept(tls, hdr) != 0) { fprintf(stderr, "ws_accept failed\n"); goto done; }
        char msg[512];
        int n = mta_fmt_version_negotiation(0, 1, msg, sizeof(msg));
        if (mta_ws_send_text(tls, msg, (size_t)n) != 0) goto done;

        char rx[512]; int is_close = 0;
        if (mta_ws_recv_text(tls, rx, sizeof(rx), &is_close) <= 0) goto done;
        printf("WS_RX_0: %s\n", rx); fflush(stdout);

        n = mta_fmt_send_request(1, "123456", "ab12", "YI M1", g_files, 2, msg, sizeof(msg));
        if (mta_ws_send_text(tls, msg, (size_t)n) != 0) goto done;

        if (mta_ws_recv_text(tls, rx, sizeof(rx), &is_close) <= 0) goto done;
        printf("WS_RX_1: %s\n", rx); fflush(stdout);

        /* Wait for status action from receiver */
        if (mta_ws_recv_text(tls, rx, sizeof(rx), &is_close) > 0 && !is_close) {
            printf("WS_RX_2: %s\n", rx); fflush(stdout);
            char type[16], name[32]; int mid = 0; const char *js = NULL;
            if (mta_ws_parse_msg(rx, type, sizeof(type), &mid, name, sizeof(name), &js) == 0) {
                n = mta_fmt_status_ack(mid, msg, sizeof(msg));
                mta_ws_send_text(tls, msg, (size_t)n);
            }
        }
    } else if (strstr(hdr, "GET /download") != NULL) {
        uint8_t scratch[4096];
        rc = mta_http_send_zip(tls, g_files, 2, NULL, mem_file_read, NULL, scratch, sizeof(scratch));
        printf("HTTP_ZIP_RC: %d\n", rc); fflush(stdout);
    }

done:
    mta_tls_close(tls);
    free(tls);
    closesocket(a->cli);
    free(a);
    return 0;
}

int main(int argc, char **argv) {
    /* Subcommand: p2p <peer_spki_b64> -> prints P2pInfo JSON */
    if (argc == 3 && strcmp(argv[1], "p2p") == 0) {
        mta_rng_ctx rng;
        mta_rng_seed(&rng, (const uint8_t *)"pc-test-seed-p2p", 16);
        mta_device_info peer;
        memset(&peer, 0, sizeof(peer));
        strncpy(peer.key_b64, argv[2], sizeof(peer.key_b64) - 1);
        peer.has_key = 1;
        char out[1024];
        int rc = mta_build_p2p_info(&rng, &peer, "abcd", "DIRECT-M1-YIM1", "12345678", "AA:BB:CC:DD:EE:FF", 8443, 2412, "YI M1", 2, out, sizeof(out));
        if (rc < 0) return 1;
        printf("%s\n", out);
        return 0;
    }

    /* Otherwise run TLS 1.2 + WS + ZIP server on 127.0.0.1:<port> */
    int port = (argc >= 2) ? atoi(argv[1]) : 18443;
    strcpy(g_files[0].name, "0/YI000001.JPG");
    strcpy(g_files[0].mime, "image/jpeg");
    g_files[0].size = 15000;
    g_fdata[0] = (uint8_t *)malloc(g_files[0].size);
    for (uint32_t i = 0; i < g_files[0].size; i++) g_fdata[0][i] = (uint8_t)((i * 37 + 13) & 0xFF);

    strcpy(g_files[1].name, "1/YI000002.MP4");
    strcpy(g_files[1].mime, "video/mp4");
    g_files[1].size = 8192;
    g_fdata[1] = (uint8_t *)malloc(g_files[1].size);
    for (uint32_t i = 0; i < g_files[1].size; i++) g_fdata[1][i] = (uint8_t)((i * 91 + 7) & 0xFF);

    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
    SOCKET srv = socket(AF_INET, SOCK_STREAM, 0);
    int one = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, (const char *)&one, sizeof(one));
    struct sockaddr_in sa;
    memset(&sa, 0, sizeof(sa));
    sa.sin_family = AF_INET;
    sa.sin_port = htons((u_short)port);
    sa.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (bind(srv, (struct sockaddr *)&sa, sizeof(sa)) != 0) { perror("bind"); return 2; }
    listen(srv, 4);
    printf("READY %d\n", port); fflush(stdout);

    HANDLE workers[2] = {0};
    int worker_count = 0;
    for (int i = 0; i < 2; i++) {
        SOCKET cli = accept(srv, NULL, NULL);
        if (cli == INVALID_SOCKET) break;
        conn_arg *a = (conn_arg *)calloc(1, sizeof(conn_arg));
        a->cli = cli;
        uint8_t seed[16];
        sprintf((char *)seed, "srv-%d-%lu", i, (unsigned long)GetTickCount());
        mta_rng_seed(&a->rng, seed, 16);
        workers[worker_count++] = CreateThread(NULL, 0, handle_client, a, 0, NULL);
    }
    if (worker_count > 0)
        WaitForMultipleObjects((DWORD)worker_count, workers, TRUE, 10000);
    for (int i = 0; i < worker_count; i++)
        CloseHandle(workers[i]);
    closesocket(srv);
    WSACleanup();
    return 0;
}
