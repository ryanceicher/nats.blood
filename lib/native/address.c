#if defined(__linux__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif

#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#if defined(_WIN32)
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#include <arpa/inet.h>
#include <sys/socket.h>
#endif

#if defined(__linux__)
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#endif

// Net.socket owns fd but cannot select a protocol. Atomically install the
// nonblocking MPTCP socket at that number, keeping ownership and close-on-exec
// intact without requiring every application to provide std.os.Libc.
int32_t bn_mptcp_socket(int32_t fd, int32_t family) {
#if defined(__linux__)
    const int mptcp = 262; // IPPROTO_MPTCP, also on older libc headers.
    int sock = socket(family, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, mptcp);
    if (sock < 0) return 0;
    int result;
    do {
        result = dup3(sock, fd, O_CLOEXEC);
    } while (result < 0 && errno == EINTR);
    close(sock);
    return result >= 0;
#else
    (void)fd;
    (void)family;
    return 0;
#endif
}

// Borrow the connected descriptor to report its local endpoint. The Blood
// runtime supplies local_port but no full getsockname result.
int32_t bn_local_addr(uint64_t raw, unsigned char *out, size_t capacity) {
    struct sockaddr_storage addr;
#if defined(_WIN32)
    const SOCKET fd = (SOCKET)raw;
    if (fd == INVALID_SOCKET) return 0;
    int size = sizeof addr;
#else
    if (raw > INT_MAX) return 0;
    const int fd = (int)raw;
    socklen_t size = sizeof addr;
#endif
    if (!out || !capacity || getsockname(fd, (struct sockaddr *)&addr, &size) != 0 || size <= 0) return 0;

    char host[INET6_ADDRSTRLEN];
    int n = 0;
    if (addr.ss_family == AF_INET && (size_t)size >= sizeof(struct sockaddr_in)) {
        const struct sockaddr_in *v4 = (const struct sockaddr_in *)&addr;
        if (!inet_ntop(AF_INET, &v4->sin_addr, host, sizeof host)) return 0;
        n = snprintf((char *)out, capacity, "%s:%u", host, (unsigned)ntohs(v4->sin_port));
    } else if (addr.ss_family == AF_INET6 && (size_t)size >= sizeof(struct sockaddr_in6)) {
        const struct sockaddr_in6 *v6 = (const struct sockaddr_in6 *)&addr;
        if (!inet_ntop(AF_INET6, &v6->sin6_addr, host, sizeof host)) return 0;
        const unsigned port = ntohs(v6->sin6_port);
        if (v6->sin6_scope_id) {
            n = snprintf((char *)out, capacity, "[%s%%%u]:%u", host, (unsigned)v6->sin6_scope_id, port);
        } else {
            n = snprintf((char *)out, capacity, "[%s]:%u", host, port);
        }
    }
    return n > 0 && (size_t)n < capacity ? n : 0;
}
