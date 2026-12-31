package main

import (
	"bytes"
	"context"
	"io"
	"time"

	"github.com/nats-io/nats.go"
	"github.com/nats-io/nats.go/jetstream"
)

func objectTest(nc *nats.Conn, cmd string) {
	js, err := jetstream.New(nc)
	check(err)
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	data := bytes.Repeat([]byte{0, 255, 32, 13, 10}, 100003)
	if cmd == "obj-create" {
		obj, err := js.CreateObjectStore(ctx, jetstream.ObjectStoreConfig{Bucket: "go", Storage: jetstream.MemoryStorage})
		check(err)
		info, err := obj.Put(ctx, jetstream.ObjectMeta{
			Name: "from/Go 🌲.bin", Description: "original", Headers: nats.Header{"Test": []string{"hi", "there"}},
			Metadata: map[string]string{"lang": "Go"}, Opts: &jetstream.ObjectMetaOptions{ChunkSize: 8192},
		}, bytes.NewReader(data))
		check(err)
		require(info.Chunks > 16 && info.Size == uint64(len(data)), "Go object size")
		_, err = obj.PutBytes(ctx, "nothing", nil)
		check(err)
		return
	}
	obj, err := js.ObjectStore(ctx, "blood")
	check(err)
	b, err := obj.GetBytes(ctx, "from Blood.bin")
	check(err)
	require(bytes.Equal(b, data), "Blood object bytes")
	meta, err := obj.GetInfo(ctx, "from Blood.bin")
	check(err)
	require(meta.Metadata["lang"] == "Blood" && len(meta.Headers["Test"]) == 2 && meta.Chunks > 16, "Blood object metadata")
	link, err := obj.GetBytes(ctx, "go/link")
	check(err)
	require(bytes.Equal(link, data), "Blood cross-bucket link")
	empty, err := obj.GetBytes(ctx, "empty")
	check(err)
	require(len(empty) == 0, "empty object data")
	check(obj.Delete(ctx, "empty"))
	marker, err := obj.Get(ctx, "empty", jetstream.GetObjectShowDeleted())
	check(err)
	deleted, err := marker.Info()
	check(err)
	body, err := io.ReadAll(marker)
	check(err)
	check(marker.Close())
	require(deleted.Deleted && len(body) == 0, "Go tombstone metadata and EOF")
	check(obj.UpdateMeta(ctx, meta.Name, jetstream.ObjectMeta{Name: "renamed", Description: "from Go"}))
}
