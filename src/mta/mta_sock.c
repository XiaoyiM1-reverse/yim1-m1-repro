#include "mta_sock.h"
#include "mta_crypto.h"

/* Verified CPU1 -> CPU2 BSD socket RPC wrappers in 3.2-cn */
typedef int (*fn_socket_t)(int, int, int, int *);
typedef int (*fn_setsockopt_t)(int, int, int, const void *, int, int *);
typedef int (*fn_bind_t)(int, const void *, int, int *);
typedef int (*fn_listen_t)(int, int, int *);
typedef int (*fn_accept_t)(int, void *, int *, int *);
typedef int (*fn_select_t)(int, void *, void *, void *, void *, int *);
typedef int (*fn_recv_t)(int, void *, int, int, int *);
typedef int (*fn_send_t)(int, const void *, int, int, int *);
typedef int (*fn_close_t)(int, int *);
typedef int (*fn_nb_t)(int, int *);

#define FW_SOCKET     ((fn_socket_t)0x0042DF68u)
#define FW_SETSOCKOPT ((fn_setsockopt_t)0x0042DE0Cu)
#define FW_BIND       ((fn_bind_t)0x0042D410u)
#define FW_LISTEN     ((fn_listen_t)0x0042D844u)
#define FW_ACCEPT     ((fn_accept_t)0x0042D340u)
#define FW_SELECT     ((fn_select_t)0x0042DAD8u)
#define FW_RECV       ((fn_recv_t)0x0042D8ACu)
#define FW_SEND       ((fn_send_t)0x0042DC30u)
#define FW_CLOSE      ((fn_close_t)0x0042D494u)
#define FW_NONBLOCK   ((fn_nb_t)0x0042E030u)

int m1_socket(int d, int t, int p, int *e)       { return FW_SOCKET(d, t, p, e); }
int m1_setsockopt(int fd, int l, int o, const void *v, int vl, int *e) { return FW_SETSOCKOPT(fd, l, o, v, vl, e); }
int m1_bind(int fd, const struct m1_sockaddr_in *a, int al, int *e) { return FW_BIND(fd, a, al, e); }
int m1_listen(int fd, int bl, int *e)            { return FW_LISTEN(fd, bl, e); }
int m1_accept(int fd, struct m1_sockaddr_in *a, int *al, int *e) { return FW_ACCEPT(fd, a, al, e); }
int m1_select(int nfds, struct m1_fd_set *r, struct m1_fd_set *w, struct m1_fd_set *ex,
              struct m1_timeval *tv, int *e)     { return FW_SELECT(nfds, r, w, ex, tv, e); }
int m1_recv(int fd, void *buf, int len, int fl, int *e) { return FW_RECV(fd, buf, len, fl, e); }
int m1_send(int fd, const void *buf, int len, int fl, int *e) { return FW_SEND(fd, buf, len, fl, e); }
int m1_closesocket(int fd, int *e)               { return FW_CLOSE(fd, e); }
int m1_set_nonblock(int fd, int *e)              { return FW_NONBLOCK(fd, e); }

int m1_tcp_listen(uint16_t port) {
    int err = 0;
    int fd = m1_socket(M1_AF_INET, M1_SOCK_STREAM, M1_IPPROTO_TCP, &err);
    if (fd < 0) return -1;
    int one = 1;
    m1_setsockopt(fd, M1_SOL_SOCKET, M1_SO_REUSEADDR, &one, 4, &err);
    struct m1_sockaddr_in sa;
    mta_memset(&sa, 0, sizeof(sa));
    sa.sin_family = M1_AF_INET;
    sa.sin_port = m1_htons(port);
    sa.sin_addr = 0;
    if (m1_bind(fd, &sa, 16, &err) < 0) {
        m1_closesocket(fd, &err);
        return -2;
    }
    if (m1_listen(fd, 4, &err) < 0) {
        m1_closesocket(fd, &err);
        return -3;
    }
    return fd;
}
