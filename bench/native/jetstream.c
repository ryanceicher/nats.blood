// Official nats.c APIs, with the same timing boundaries as jetstream.go.
#define _POSIX_C_SOURCE 200809L
#include "benchmark.h"
#include <inttypes.h>

struct bench {
    jsCtx *js;
    natsSubscription *sub;
    const char *subject;
    unsigned char *data;
    int size;
    bool synchronous;
    bool preload;
};

static int bench_replicas(void) {
    const char *value = getenv("BENCH_REPLICAS");
    return value && !strcmp(value, "3") ? 3 : 1;
}

static void verify_ack(jsPubAck *ack, const unsigned char *data) {
    if (!ack || ack->Duplicate) {
        fprintf(stderr, "missing or duplicate publish acknowledgment\n");
        exit(1);
    }
    unsigned char expected[8];
    sequence(expected, ack->Sequence);
    if (memcmp(data, expected, sizeof expected)) {
        fprintf(stderr, "wrong sequence in publish acknowledgment\n");
        exit(1);
    }
}

static void ack_handler(jsCtx *js, natsMsg *msg, jsPubAck *ack, jsPubAckErr *err, void *closure) {
    (void)js;
    (void)closure;
    if (err || !msg || natsMsg_GetDataLength(msg) < 8) {
        fprintf(stderr, "async publish failed\n");
        exit(1);
    }
    verify_ack(ack, (const unsigned char *)natsMsg_GetData(msg));
    natsMsg_Destroy(msg);
}

static void write_batch(struct bench *b, int first, int count) {
    for (int i = first; i < first + count; ++i) {
        sequence(b->data, i);
        if (b->synchronous) {
            jsPubAck *ack = NULL;
            check(js_Publish(&ack, b->js, b->subject, b->data, b->size, NULL, NULL));
            verify_ack(ack, b->data);
            jsPubAck_Destroy(ack);
        } else {
            check(js_PublishAsync(b->js, b->subject, b->data, b->size, NULL));
        }
    }
    if (!b->synchronous) check(js_PublishAsyncComplete(b->js, NULL));
}

static void exchange(struct bench *b, int first, int count) {
    if (!b->preload) write_batch(b, first, count);
    if (!b->sub) return;

    natsMsgList messages = {0};
    check(natsSubscription_Fetch(&messages, b->sub, count, 5000, NULL));
    if (messages.Count != count) {
        fprintf(stderr, "short JetStream fetch: got %d, expected %d\n", messages.Count, count);
        exit(1);
    }
    for (int i = 0; i < count; ++i) {
        natsMsg *msg = messages.Msgs[i];
        sequence(b->data, first + i);
        if (strcmp(natsMsg_GetSubject(msg), b->subject) || natsMsg_GetDataLength(msg) != b->size ||
            memcmp(natsMsg_GetData(msg), b->data, b->size)) {
            fprintf(stderr, "invalid JetStream delivery at %d\n", first + i);
            exit(1);
        }
        check(natsMsg_Ack(msg, NULL));
    }
    natsMsgList_Destroy(&messages);
}

static void setup(struct bench *b, natsConnection *nc, const char *name, bool consumer) {
    jsOptions opts;
    check(jsOptions_Init(&opts));
    opts.PublishAsync.MaxPending = 4096;
    opts.PublishAsync.AckHandler = ack_handler;
    check(natsConnection_JetStream(&b->js, nc, &opts));
    jsStreamConfig sc;
    check(jsStreamConfig_Init(&sc));
    sc.Name = name;
    sc.Subjects = &b->subject;
    sc.SubjectsLen = 1;
    sc.Storage = bench_storage();
    sc.Replicas = bench_replicas();
    jsStreamInfo *si = NULL;
    check(js_AddStream(&si, b->js, &sc, NULL, NULL));
    jsStreamInfo_Destroy(si);
    if (!consumer) return;

    jsConsumerConfig cfg;
    check(jsConsumerConfig_Init(&cfg));
    cfg.Durable = "reader";
    cfg.AckPolicy = js_AckExplicit;
    cfg.MaxAckPending = 8192;
    jsConsumerInfo *ci = NULL;
    check(js_AddConsumer(&ci, b->js, name, &cfg, NULL, NULL));
    jsConsumerInfo_Destroy(ci);
    jsSubOptions sub;
    check(jsSubOptions_Init(&sub));
    sub.Stream = name;
    sub.Consumer = "reader";
    check(js_PullSubscribe(&b->sub, b->js, b->subject, "reader", NULL, &sub, NULL));
}

static void verify(struct bench *b, const char *name, uint64_t count) {
    jsStreamInfo *si = NULL;
    check(js_GetStreamInfo(&si, b->js, name, NULL, NULL));
    if (bench_replicas() == 3 && (!si->Config || si->Config->Replicas != 3 ||
                                  !si->Cluster || si->Cluster->ReplicasLen != 2)) {
        fprintf(stderr, "wrong replica count\n");
        exit(1);
    }
    if (bench_replicas() == 3 && si->Cluster->Leader) printf("%s ", si->Cluster->Leader);
    if (si->State.Msgs != count || si->State.LastSeq != count) {
        fprintf(stderr, "stream count mismatch\n");
        exit(1);
    }
    jsStreamInfo_Destroy(si);
    if (!b->sub) return;
    // Check the separately processed ACK queue outside elapsed time.
    uint64_t start = now_ns();
    for (;;) {
        jsConsumerInfo *ci = NULL;
        check(js_GetConsumerInfo(&ci, b->js, name, "reader", NULL, NULL));
        bool delivered = !ci->NumPending && !ci->NumRedelivered &&
                         ci->Delivered.Stream == count && ci->Delivered.Consumer == count;
        uint64_t stream = ci->AckFloor.Stream, consumer = ci->AckFloor.Consumer;
        int64_t pending = ci->NumAckPending;
        jsConsumerInfo_Destroy(ci);
        if (!delivered) {
            fprintf(stderr, "consumer delivery mismatch for %" PRIu64 " messages\n", count);
            exit(1);
        }
        if (!pending && stream == count && consumer == count) break;
        if (stream > count || consumer > count || now_ns() - start >= 1000000000) {
            fprintf(stderr, "consumer acknowledgment mismatch: expected %" PRIu64
                    ", stream %" PRIu64 ", consumer %" PRIu64 ", pending %" PRId64 "\n",
                    count, stream, consumer, pending);
            exit(1);
        }
        nats_Sleep(2);
    }
    natsSubscription_Destroy(b->sub);
}

void bench_js(natsConnection *nc, const char *mode, int total, int size, int batch) {
    if (total > 1000000 || total > 134217728 / size)
        exit(2);

    natsInbox *inbox = NULL;
    check(natsInbox_Create(&inbox));
    const char *suffix = strrchr(inbox, '.');
    if (!suffix || strlen(suffix) > 80) exit(2);
    char name[96], subject[112];
    snprintf(name, sizeof name, "BENCH_%s", suffix + 1);
    snprintf(subject, sizeof subject, "bench.%s", name);
    natsInbox_Destroy(inbox);
    if (strcmp(mode, "pub") && strcmp(mode, "pull") && strcmp(mode, "round")) {
        if (batch != 1) exit(2);
        bench_store(nc, name, mode, total, size);
        return;
    }
    struct bench b = {.subject = subject, .size = size, .data = malloc(size),
                      .synchronous = batch == 1, .preload = !strcmp(mode, "pull")};
    uint64_t *samples = batch == 1 ? malloc(total * sizeof *samples) : NULL;
    if (!b.data || (batch == 1 && !samples)) abort();
    memset(b.data, 'x', size);
    setup(&b, nc, name, strcmp(mode, "pub") != 0);
    int warm = ((size > 2048 ? 1048576 / size : 512) / batch + 1) * batch;
    if (b.preload) {
        for (int i = 0; i < total + warm; i += batch) {
            int left = total + warm - i;
            write_batch(&b, i + 1, left < batch ? left : batch);
        }
    }
    for (int i = 0; i < warm; i += batch) exchange(&b, i + 1, batch);
    check(natsConnection_FlushTimeout(nc, 5000));
    uint64_t start = now_ns();
    for (int i = 0; i < total; i += batch) {
        uint64_t before = samples ? now_ns() : 0;
        exchange(&b, warm + i + 1, total - i < batch ? total - i : batch);
        if (samples) samples[i] = now_ns() - before;
    }
    check(natsConnection_FlushTimeout(nc, 5000));
    uint64_t elapsed = now_ns() - start, p50 = 0, p99 = 0;
    verify(&b, name, total + warm);
    check(js_DeleteStream(b.js, name, NULL, NULL));
    jsCtx_Destroy(b.js);
    if (samples) {
        qsort(samples, total, sizeof *samples, compare);
        p50 = samples[(total - 1) / 2];
        p99 = samples[((uint64_t)total * 99 - 1) / 100];
    }
    printf("%d %" PRIu64 " %" PRIu64 " %" PRIu64 "\n", total, elapsed, p50, p99);
    free(samples);
    free(b.data);
}
