// Synchronous subscriber using the public APIs of the official NATS C client.
#define _POSIX_C_SOURCE 200809L
#include "benchmark.h"

static const char topic[] = "bench.loop";

static void exchange(natsConnection *nc, natsSubscription *sub, unsigned char *data,
                     int size, int first, int count) {
    if (!sub) {
        natsMsg *reply = NULL;
        sequence(data, first);
        check(natsConnection_Request(&reply, nc, "bench.echo", data, size, 5000));
        if (natsMsg_GetDataLength(reply) != size || memcmp(natsMsg_GetData(reply), data, size)) {
            fprintf(stderr, "request response mismatch\n");
            exit(1);
        }
        natsMsg_Destroy(reply);
        return;
    }
    for (int i = first; i < first + count; i++) {
        sequence(data, i);
        check(natsConnection_Publish(nc, topic, data, size));
    }
    for (int i = first; i < first + count; i++) {
        natsMsg *msg = NULL;
        check(natsSubscription_NextMsg(&msg, sub, 5000));
        sequence(data, i);
        if (strcmp(natsMsg_GetSubject(msg), topic) || natsMsg_GetDataLength(msg) != size ||
            memcmp(natsMsg_GetData(msg), data, size)) {
            fprintf(stderr, "invalid delivery at sequence %d\n", i);
            exit(1);
        }
        natsMsg_Destroy(msg);
    }
}

static int positive(const char *s, int max) {
    char *end;
    long n = strtol(s, &end, 10);
    if (*end || n < 1 || n > max) exit(2);
    return (int)n;
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--version")) {
        puts(nats_GetVersion());
        return 0;
    }
    const char *addr = getenv("NATS_ADDR");
    bool js = argc == 6 && !strcmp(argv[1], "jsbench");
    bool rpc = argc == 5 && !strcmp(argv[1], "rpcbench");
    bool parallel = argc == 5 && !strcmp(argv[1], "rpc-parallel");
    if (!addr || (!js && !rpc && !parallel && (argc != 5 || strcmp(argv[1], "bench")))) return 2;
    int total = positive(argv[2 + js], 100000000);
    int size = positive(argv[3 + js], 1048576);
    int batch = positive(argv[4 + js], 4096);
    if ((rpc && batch != 1) || size < 8 || batch > 1048576 / size) return 2;

    char url[256];
    if (snprintf(url, sizeof url, "nats://%s", addr) >= (int)sizeof url) return 2;
    natsOptions *opts = NULL;
    natsConnection *nc = NULL;
    natsSubscription *sub = NULL;
    check(natsOptions_Create(&opts));
    check(natsOptions_SetURL(opts, url));
    const char *ca = getenv("NATS_CA_FILE");
    if (ca && *ca) {
        check(natsOptions_SetSecure(opts, true));
        check(natsOptions_LoadCATrustedCertificates(opts, ca));
        check(natsOptions_SetExpectedHostname(opts, "localhost"));
    }
    check(natsOptions_SetAllowReconnect(opts, false));
    check(natsOptions_SetIOBufSize(opts, 32768));
    // Avoid a flusher handoff for single messages and a batching delay for bursts.
    if (batch == 1 || parallel) check(natsOptions_SetSendAsap(opts, true));
    else check(natsOptions_SetFlusherWaitMicros(opts, 0));
    check(natsConnection_Connect(&nc, opts));
    if (js || parallel) {
        if (parallel) bench_parallel(nc, total, size, batch);
        else bench_js(nc, argv[2], total, size, batch);
        natsConnection_Destroy(nc);
        natsOptions_Destroy(opts);
        nats_Close();
        return 0;
    }
    if (!rpc) check(natsConnection_SubscribeSync(&sub, nc, topic));
    check(natsConnection_FlushTimeout(nc, 5000));

    unsigned char *data = malloc(size);
    uint64_t *samples = batch == 1 ? malloc(total * sizeof *samples) : NULL;
    if (!data || (batch == 1 && !samples)) abort();
    memset(data, 'x', size);
    int warm = (size > 1024 ? 1048576 / size : 1024) / batch + 1;
    for (int i = 0; i < warm; i++)
        exchange(nc, sub, data, size, total + i * batch, batch);

    uint64_t start = now_ns();
    for (int done = 0; done < total; done += batch) {
        int count = total - done < batch ? total - done : batch;
        uint64_t before = samples ? now_ns() : 0;
        exchange(nc, sub, data, size, done, count);
        if (samples) samples[done] = now_ns() - before;
    }
    uint64_t elapsed = now_ns() - start, p50 = 0, p99 = 0;
    if (samples) {
        qsort(samples, total, sizeof *samples, compare);
        p50 = samples[(total - 1) / 2];
        p99 = samples[((uint64_t)total * 99 - 1) / 100];
    }
    printf("%d %" PRIu64 " %" PRIu64 " %" PRIu64 "\n", total, elapsed, p50, p99);
    free(samples);
    free(data);
    if (sub) natsSubscription_Destroy(sub);
    natsConnection_Destroy(nc);
    natsOptions_Destroy(opts);
    nats_Close();
    return 0;
}
