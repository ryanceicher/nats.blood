// Same named-object overwrite and one-key workload as the other clients.
#define _POSIX_C_SOURCE 200809L
#include "benchmark.h"

struct store_bench {
    kvStore *kv;
    objStore *obj;
    uint64_t revision;
    unsigned char *data;
    int size;
    bool read, cas;
};

static void verify_value(struct store_bench *b) {
    if (b->kv) {
        kvEntry *e = NULL;
        check(kvStore_Get(&e, b->kv, "key"));
        if (kvEntry_Revision(e) != b->revision || kvEntry_ValueLen(e) != b->size ||
            memcmp(kvEntry_Value(e), b->data, b->size)) {
            fprintf(stderr, "KV revision or payload mismatch\n");
            exit(1);
        }
        kvEntry_Destroy(e);
    } else {
        void *bytes = NULL;
        int len = 0;
        check(objStore_GetBytes(&bytes, &len, b->obj, "blob", NULL));
        if (len != b->size || memcmp(bytes, b->data, len)) {
            fprintf(stderr, "object payload mismatch\n");
            exit(1);
        }
        free(bytes);
    }
}

static void store_op(struct store_bench *b, int i) {
    if (b->read && i) {
        verify_value(b);
        return;
    }
    sequence(b->data, i);
    if (b->kv) {
        uint64_t next;
        if (b->cas && i)
            check(kvStore_Update(&next, b->kv, "key", b->data, b->size, b->revision));
        else
            check(kvStore_Put(&next, b->kv, "key", b->data, b->size));
        if (next != b->revision + 1) {
            fprintf(stderr, "KV revision mismatch\n");
            exit(1);
        }
        b->revision = next;
    } else {
        objStoreInfo *info = NULL;
        check(objStore_PutBytes(&info, b->obj, "blob", b->data, b->size));
        if (info->Size != (uint64_t)b->size || info->Chunks != ((uint32_t)b->size+131071)/131072) {
            fprintf(stderr, "object size mismatch\n");
            exit(1);
        }
        objStoreInfo_Destroy(info);
    }
}

void bench_store(natsConnection *nc, const char *name, const char *mode, int total, int size) {
    jsCtx *js = NULL;
    check(natsConnection_JetStream(&js, nc, NULL));
    struct store_bench b = {.size = size, .data = malloc(size)};
    uint64_t *samples = malloc(total * sizeof *samples);
    if (!samples || !b.data) abort();
    memset(b.data, 'x', size);
    if (!strcmp(mode, "kv-get") || !strcmp(mode, "kv-put") || !strcmp(mode, "kv-cas")) {
        kvConfig cfg;
        check(kvConfig_Init(&cfg));
        cfg.Bucket = name;
        cfg.StorageType = bench_storage();
        check(js_CreateKeyValue(&b.kv, js, &cfg));
        b.read = !strcmp(mode, "kv-get");
        b.cas = !strcmp(mode, "kv-cas");
    } else if (!strcmp(mode, "obj-put") || !strcmp(mode, "obj-get")) {
        objStoreConfig cfg;
        check(objStoreConfig_Init(&cfg));
        cfg.Bucket = name;
        cfg.Storage = bench_storage();
        check(js_CreateObjectStore(&b.obj, js, &cfg));
        b.read = !strcmp(mode, "obj-get");
    } else exit(2);
    int warm = b.kv ? 64 : 3;
    for (int i = 0; i <= warm; ++i) store_op(&b, i);
    uint64_t start = now_ns();
    for (int i = 0; i < total; ++i) {
        uint64_t before = now_ns();
        store_op(&b, warm + i + 1);
        samples[i] = now_ns() - before;
    }
    uint64_t elapsed = now_ns() - start;
    verify_value(&b);
    if (b.kv) {
        kvStore_Destroy(b.kv);
        check(js_DeleteKeyValue(js, name));
    } else {
        objStore_Destroy(b.obj);
        check(js_DeleteObjectStore(js, name));
    }
    jsCtx_Destroy(js);
    qsort(samples, total, sizeof *samples, compare);
    printf("%d %" PRIu64 " %" PRIu64 " %" PRIu64 "\n", total, elapsed,
           samples[(total - 1) / 2], samples[((uint64_t)total * 99 - 1) / 100]);
    free(samples);
    free(b.data);
}
