package main

import (
	"bytes"
	"context"
	"time"

	"github.com/nats-io/nats.go"
	"github.com/nats-io/nats.go/jetstream"
)

func keyValueTest(nc *nats.Conn, cmd string) {
	js, err := jetstream.New(nc)
	check(err)
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	data := []byte{0, 255, 32, 13, 10}
	if cmd == "kv-create" {
		kv, err := js.CreateKeyValue(ctx, jetstream.KeyValueConfig{
			Bucket: "from_go", History: 6, Storage: jetstream.MemoryStorage,
			Metadata: map[string]string{"source": "Go"},
		})
		check(err)
		_, err = kv.Create(ctx, "item.1", data)
		check(err)
		_, err = kv.PutString(ctx, "item.2", "remove")
		check(err)
		check(kv.Delete(ctx, "item.2"))
		return
	}
	kv, err := js.KeyValue(ctx, "from_go")
	check(err)
	e, err := kv.Get(ctx, "item.1")
	check(err)
	require(string(e.Value()) == "updated" && e.Revision() == 4, "Blood KV update")
	e, err = kv.Get(ctx, "item.2")
	check(err)
	require(string(e.Value()) == "recreated" && e.Revision() == 5, "Blood KV create over tombstone")
	other, err := js.KeyValue(ctx, "from_blood")
	check(err)
	status, err := other.Status(ctx)
	check(err)
	require(status.History() == 4 && status.IsCompressed(), "Blood KV configuration")
	history, err := other.History(ctx, "binary")
	check(err)
	require(len(history) == 3 && bytes.Equal(history[0].Value(), data), "Blood KV history")
	require(history[1].Operation() == jetstream.KeyValueDelete && string(history[2].Value()) == "final", "Blood KV tombstone")
	_, err = other.Update(ctx, "binary", []byte("from Go"), history[2].Revision())
	check(err)
	check(other.Purge(ctx, "other"))
}
