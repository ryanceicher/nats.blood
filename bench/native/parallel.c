#define _POSIX_C_SOURCE 200809L
#include "benchmark.h"
#include <pthread.h>

typedef struct {
    natsConnection *nc;
    int count, size, workers, warmup, id;
    pthread_barrier_t *ready, *start;
    uint64_t end;
    uint64_t *samples;
} caller;

static void exchange(caller *w, unsigned char *data, int seq) {
    natsMsg *m = NULL;
    sequence(data, seq);
    check(natsConnection_Request(&m, w->nc, "bench.echo", data, w->size, 5000));
    if (natsMsg_GetDataLength(m) != w->size || memcmp(natsMsg_GetData(m), data, w->size)) {
        fprintf(stderr, "request response mismatch\n");
        exit(1);
    }
    natsMsg_Destroy(m);
}

static void rendezvous(pthread_barrier_t *barrier) {
    int result = pthread_barrier_wait(barrier);
    if (result && result != PTHREAD_BARRIER_SERIAL_THREAD) abort();
}

static void *worker(void *argument) {
    caller *w = argument;
    unsigned char *data = malloc(w->size);
    if (!data) abort();
    memset(data, 'x', w->size);
    for (int i = w->id; i < w->warmup; i += w->workers)
        exchange(w, data, w->count + i);
    rendezvous(w->ready);
    rendezvous(w->start);
    int n = 0;
    for (int i = w->id; i < w->count; i += w->workers) {
        uint64_t before = now_ns();
        exchange(w, data, i);
        w->samples[n++] = now_ns() - before;
    }
    w->end = now_ns();
    free(data);
    return NULL;
}

void bench_parallel(natsConnection *nc, int count, int size, int workers) {
    if (workers > 128 || count < workers || count > 10000000) exit(2);
    int warm = (size > 1024 ? 1048576 / size : 1024) + 1;
    if (workers > warm) warm = workers;
    pthread_barrier_t ready, start;
    if (pthread_barrier_init(&ready, NULL, workers + 1) ||
        pthread_barrier_init(&start, NULL, workers + 1)) abort();
    pthread_t threads[128];
    caller calls[128];
    uint64_t *samples = malloc(count * sizeof *samples);
    if (!samples) abort();
    int offset = 0;
    check(natsConnection_FlushTimeout(nc, 5000));
    for (int i = 0; i < workers; i++) {
        calls[i] = (caller){nc, count, size, workers, warm, i, &ready, &start, 0, samples + offset};
        offset += count / workers + (i < count % workers);
        if (pthread_create(&threads[i], NULL, worker, &calls[i])) abort();
    }
    rendezvous(&ready);
    uint64_t begin = now_ns(), end = begin;
    rendezvous(&start);
    for (int i = 0; i < workers; i++) {
        if (pthread_join(threads[i], NULL)) abort();
        if (calls[i].end > end) end = calls[i].end;
    }
    if (offset != count) abort();
    pthread_barrier_destroy(&ready);
    pthread_barrier_destroy(&start);
    qsort(samples, count, sizeof *samples, compare);
    printf("%d %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
           count, end - begin, samples[(count - 1)/2], samples[((uint64_t)count*99 - 1)/100]);
    free(samples);
}
