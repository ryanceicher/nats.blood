package main

import (
	"bytes"
	"context"
	"encoding/binary"
	"fmt"
	"log"
	"slices"
	"time"

	"github.com/nats-io/nats.go/jetstream"
)

func storeSamples(n, warm int, exchange func(int)) {
	for i := 1; i <= warm; i++ {
		exchange(i)
	}
	samples := make([]int64, n)
	start := time.Now()
	for i := range n {
		before := time.Now()
		exchange(warm + i + 1)
		samples[i] = time.Since(before).Nanoseconds()
	}
	elapsed := time.Since(start).Nanoseconds()
	slices.Sort(samples)
	fmt.Println(n, elapsed, samples[(n-1)/2], samples[(n*99-1)/100])
}

func benchmarkStore(ctx context.Context, js jetstream.JetStream, name, mode string, n, size int) {
	data := bytes.Repeat([]byte{'x'}, size)
	binary.LittleEndian.PutUint64(data, 0)
	switch mode {
	case "kv-get", "kv-put", "kv-cas":
		kv, err := js.CreateKeyValue(ctx, jetstream.KeyValueConfig{Bucket: name, Storage: benchStorage()})
		must(err)
		defer func() { must(js.DeleteKeyValue(ctx, name)) }()
		rev, err := kv.Put(ctx, "key", data)
		must(err)
		if rev != 1 {
			log.Fatal("expected an empty bucket")
		}
		read := func() {
			entry, err := kv.Get(ctx, "key")
			must(err)
			if entry.Revision() != rev || !bytes.Equal(entry.Value(), data) {
				log.Fatal("KV revision or payload mismatch")
			}
		}
		storeSamples(n, 64, func(seq int) {
			if mode == "kv-get" {
				read()
				return
			}
			binary.LittleEndian.PutUint64(data, uint64(seq))
			var next uint64
			if mode == "kv-cas" {
				next, err = kv.Update(ctx, "key", data, rev)
			} else {
				next, err = kv.Put(ctx, "key", data)
			}
			must(err)
			if next != rev+1 {
				log.Fatal("KV revision mismatch")
			}
			rev = next
		})
		read()
	case "obj-get", "obj-put":
		obj, err := js.CreateObjectStore(ctx, jetstream.ObjectStoreConfig{Bucket: name, Storage: benchStorage()})
		must(err)
		defer func() { must(js.DeleteObjectStore(ctx, name)) }()
		_, err = obj.PutBytes(ctx, "blob", data)
		must(err)
		read := func() {
			got, err := obj.GetBytes(ctx, "blob")
			must(err)
			if !bytes.Equal(got, data) {
				log.Fatal("object payload mismatch")
			}
		}
		storeSamples(n, 3, func(seq int) {
			if mode == "obj-get" {
				read()
				return
			}
			binary.LittleEndian.PutUint64(data, uint64(seq))
			info, err := obj.PutBytes(ctx, "blob", data)
			must(err)
			if info.Size != uint64(size) || info.Chunks != uint32((size+131071)/131072) {
				log.Fatal("object size mismatch")
			}
		})
		read()
	default:
		log.Fatal("unknown JetStream workload")
	}
}
