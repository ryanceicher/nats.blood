#pragma once
#include <nats.h>
#include <string.h>
#include <time.h>

static inline void check(natsStatus status) {
    if (status != NATS_OK) {
        fprintf(stderr, "nats.c: %s\n", natsStatus_GetText(status));
        nats_PrintLastErrorStack(stderr);
        exit(1);
    }
}

static inline jsStorageType bench_storage(void) {
    const char *mode = getenv("BENCH_STORAGE");
    return mode && !strcmp(mode, "file") ? js_FileStorage : js_MemoryStorage;
}

static inline uint64_t now_ns(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) abort();
    return (uint64_t)ts.tv_sec * 1000000000 + ts.tv_nsec;
}

static inline void sequence(unsigned char *data, uint64_t seq) {
    for (int j = 0; j < 8; j++) data[j] = (unsigned char)(seq >> (8 * j));
}

static int compare(const void *a, const void *b) {
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

void bench_parallel(natsConnection *, int, int, int);
void bench_js(natsConnection *, const char *, int, int, int);
void bench_store(natsConnection *, const char *, const char *, int, int);
