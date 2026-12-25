#ifndef MTA_SOCK_H
#define MTA_SOCK_H

#include <stdint.h>

/* Thin wrapper over Yi M1 3.2-cn CPU1 BSD Socket RPCs (0x42D340..0x42DF68).
 * All addresses verified in listing/text.lst. */

#define M1_AF_INET       1
#define M1_SOCK_STREAM   1
#define M1_SOCK_DGRAM    2
#define M1_IPPROTO_TCP   0
#define M1_SOL_SOCKET    0xFFFF
#define M1_SO_REUSEADDR  3

struct m1_sockaddr_in {
    uint16_t sin_family;
    uint16_t sin_port;
    uint32_t sin_addr;
    uint8_t  sin_zero[8];
};

struct m1_fd_set {
    uint32_t bits[2]; /* 64 sockets */
};

struct m1_timeval {
    int32_t tv_sec;
    int32_t tv_usec;
};

static inline uint16_t m1_htons(uint16_t x) {
    return (uint16_t)((x >> 8) | (x << 8));
}
static inline void m1_fd_zero(struct m1_fd_set *s) { s->bits[0] = 0; s->bits[1] = 0; }
static inline void m1_fd_set(int fd, struct m1_fd_set *s) {
    if (fd >= 0 && fd < 64) s->bits[fd >> 5] |= (1u << (fd & 31));
}
static inline int m1_fd_isset(int fd, const struct m1_fd_set *s) {
    if (fd >= 0 && fd < 64) return (s->bits[fd >> 5] & (1u << (fd & 31))) != 0;
    return 0;
}

int m1_socket(int domain, int type, int proto, int *err);
int m1_setsockopt(int fd, int level, int optname, const void *val, int optlen, int *err);
int m1_bind(int fd, const struct m1_sockaddr_in *addr, int addrlen, int *err);
int m1_listen(int fd, int backlog, int *err);
int m1_accept(int fd, struct m1_sockaddr_in *addr, int *addrlen, int *err);
int m1_select(int nfds, struct m1_fd_set *rfds, struct m1_fd_set *wfds, struct m1_fd_set *efds,
              struct m1_timeval *tv, int *err);
int m1_recv(int fd, void *buf, int len, int flags, int *err);
int m1_send(int fd, const void *buf, int len, int flags, int *err);
int m1_closesocket(int fd, int *err);
int m1_set_nonblock(int fd, int *err);

/* Blocking TCP listen helper on 0.0.0.0:<port> */
int m1_tcp_listen(uint16_t port);

#endif
