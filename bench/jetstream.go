package main

import (
	"bytes"
	"context"
	"encoding/binary"
	"fmt"
	"log"
	"os"
	"slices"
	"strings"
	"time"

	"github.com/nats-io/nats.go"
	"github.com/nats-io/nats.go/jetstream"
)

func benchStorage() jetstream.StorageType {
	if os.Getenv("BENCH_STORAGE") == "file" {
		return jetstream.FileStorage
	}
	return jetstream.MemoryStorage
}

func benchmarkJS(nc *nats.Conn, mode string, total, size, batch int) {
	if total > 1000000 || size < 8 || size > 1048576 || batch > 4096 ||
		batch*size > 1048576 || total*size > 134217728 {
		log.Fatal("invalid JetStream workload")
	}
	name := "BENCH_" + strings.TrimPrefix(nats.NewInbox(), "_INBOX.")
	subject := "bench." + name
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()
	js, err := jetstream.New(nc, jetstream.WithPublishAsyncMaxPending(4096))
	must(err)
	if mode != "pub" && mode != "pull" && mode != "round" {
		if batch != 1 {
			log.Fatal("store benchmarks require batch size one")
		}
		benchmarkStore(ctx, js, name, mode, total, size)
		return
	}
	replicas := 1
	if os.Getenv("BENCH_REPLICAS") == "3" {
		replicas = 3
	}
	stream, err := js.CreateStream(ctx, jetstream.StreamConfig{
		Name: name, Subjects: []string{subject}, Storage: benchStorage(), Replicas: replicas,
	})
	must(err)
	defer func() { must(js.DeleteStream(ctx, name)) }()
	var consumer jetstream.Consumer
	if mode != "pub" {
		consumer, err = stream.CreateConsumer(ctx, jetstream.ConsumerConfig{
			Durable: "reader", AckPolicy: jetstream.AckExplicitPolicy, MaxAckPending: 8192,
		})
		must(err)
	}

	// Keep each submitted Go slice stable until its future completes.
	payload := bytes.Repeat([]byte{'x'}, batch*size)
	futures := make([]jetstream.PubAckFuture, batch)
	noRetry := jetstream.WithRetryAttempts(0)
	write := func(first, n int) {
		if batch == 1 {
			binary.LittleEndian.PutUint64(payload, uint64(first))
			ack, err := js.Publish(ctx, subject, payload, noRetry)
			must(err)
			if ack.Sequence != uint64(first) || ack.Duplicate {
				log.Fatal("sync ack mismatch")
			}
			return
		}
		for i := 0; i < n; i++ {
			data := payload[i*size : (i+1)*size]
			binary.LittleEndian.PutUint64(data, uint64(first+i))
			futures[i], err = js.PublishAsync(subject, data, noRetry)
			must(err)
		}
		for i, f := range futures[:n] {
			select {
			case a := <-f.Ok():
				if a.Sequence != uint64(first+i) || a.Duplicate {
					log.Fatal("async ack mismatch")
				}
			case e := <-f.Err():
				log.Fatal(e)
			case <-ctx.Done():
				log.Fatal(ctx.Err())
			}
		}
	}
	read := func(first, n int) {
		msgs, err := consumer.Fetch(n, jetstream.FetchMaxWait(5*time.Second))
		must(err)
		i := first
		for m := range msgs.Messages() {
			data := payload[:size]
			binary.LittleEndian.PutUint64(data, uint64(i))
			if m.Subject() != subject || !bytes.Equal(m.Data(), data) {
				log.Fatalf("data mismatch at %d", i)
			}
			must(m.Ack())
			i++
		}
		must(msgs.Error())
		if i != first+n {
			log.Fatal("short JetStream fetch")
		}
	}
	exchange := func(first, n int) {
		if mode != "pull" {
			write(first, n)
		}
		if mode != "pub" {
			read(first, n)
		}
	}
	warm := (min(512, 1048576/size)/batch + 1) * batch
	if mode == "pull" {
		for sent := 0; sent < warm+total; sent += batch {
			write(sent+1, min(batch, warm+total-sent))
		}
	}
	for i := 0; i < warm; i += batch {
		exchange(i+1, batch)
	}
	must(nc.Flush())
	var samples []int64
	if batch == 1 {
		samples = make([]int64, 0, total)
	}
	start := time.Now()
	for done := 0; done < total; done += batch {
		var before time.Time
		if batch == 1 {
			before = time.Now()
		}
		exchange(warm+done+1, min(batch, total-done))
		if batch == 1 {
			samples = append(samples, time.Since(before).Nanoseconds())
		}
	}
	must(nc.Flush())
	elapsed := time.Since(start).Nanoseconds()
	info, err := stream.Info(ctx)
	must(err)
	if replicas == 3 && (info.Config.Replicas != 3 || info.Cluster == nil || len(info.Cluster.Replicas) != 2) {
		log.Fatal("wrong replica count")
	}
	if replicas == 3 {
		fmt.Print(info.Cluster.Leader, " ")
	}
	if info.State.Msgs != uint64(total+warm) || info.State.LastSeq != uint64(total+warm) {
		log.Fatal("stream count mismatch")
	}
	if mode != "pub" {
		verifyConsumer(ctx, consumer, uint64(total+warm))
	}
	var p50, p99 int64
	if batch == 1 {
		slices.Sort(samples)
		p50 = samples[(total-1)/2]
		p99 = samples[(total*99-1)/100]
	}
	fmt.Println(total, elapsed, p50, p99)
}

// The consumer's ACK queue may still be processing the flushed frames.
func verifyConsumer(ctx context.Context, consumer jetstream.Consumer, count uint64) {
	start := time.Now()
	for {
		ci, err := consumer.Info(ctx)
		must(err)
		if ci.NumPending != 0 || ci.NumRedelivered != 0 || ci.Delivered.Stream != count || ci.Delivered.Consumer != count {
			log.Fatalf("consumer delivery mismatch for %d messages", count)
		}
		floor := ci.AckFloor
		if ci.NumAckPending == 0 && floor.Stream == count && floor.Consumer == count {
			return
		}
		if floor.Stream > count || floor.Consumer > count || time.Since(start) >= time.Second {
			log.Fatalf("consumer acknowledgment mismatch: expected %d, stream %d, consumer %d, pending %d",
				count, floor.Stream, floor.Consumer, ci.NumAckPending)
		}
		time.Sleep(2 * time.Millisecond)
	}
}
