// The reference client uses the public synchronous subscription API from nats.go.
package main

import (
	"bytes"
	"context"
	"encoding/binary"
	"fmt"
	"io"
	"log"
	"os"
	"slices"
	"strconv"
	"time"

	"github.com/nats-io/nats.go"
)

const topic = "bench.loop"

func must(err error) {
	if err != nil {
		log.Fatal(err)
	}
}

func positive(s string) int {
	n, err := strconv.Atoi(s)
	if err != nil || n < 1 {
		log.Fatal("expected positive integer")
	}
	return n
}

func subscribe(nc *nats.Conn, subject string) *nats.Subscription {
	sub, err := nc.SubscribeSync(subject)
	must(err)
	must(nc.Flush())
	return sub
}

// Every client gets the same responder on a separate process and connection.
// The harness checks that it saw exactly the warmup and measured requests.
func echo(nc *nats.Conn, count int) {
	sub := subscribe(nc, "bench.echo")
	fmt.Println("ready")
	for range count {
		msg, err := sub.NextMsg(5 * time.Second)
		must(err)
		must(msg.Respond(msg.Data))
	}
	must(nc.Flush())
}

func benchmark(nc *nats.Conn, total, size, batch int, rpc bool) {
	if total > 100000000 || size < 8 || size > 1048576 || batch > 4096 || size*batch > 1048576 {
		log.Fatal("invalid workload")
	}
	var sub *nats.Subscription
	if rpc {
		if batch != 1 {
			log.Fatal("RPC requires batch 1")
		}
	} else {
		sub = subscribe(nc, topic)
	}
	data := bytes.Repeat([]byte{'x'}, size)
	exchange := func(first, n int) {
		if rpc {
			binary.LittleEndian.PutUint64(data, uint64(first))
			reply, err := nc.Request("bench.echo", data, 5*time.Second)
			must(err)
			if !bytes.Equal(reply.Data, data) {
				log.Fatal("request response mismatch")
			}
			return
		}
		for i := first; i < first+n; i++ {
			binary.LittleEndian.PutUint64(data, uint64(i))
			must(nc.Publish(topic, data))
		}
		for i := first; i < first+n; i++ {
			msg, err := sub.NextMsgWithContext(context.Background())
			must(err)
			binary.LittleEndian.PutUint64(data, uint64(i))
			if msg.Subject != topic || !bytes.Equal(msg.Data, data) {
				log.Fatalf("invalid delivery at sequence %d", i)
			}
		}
	}
	for i := 0; i < min(1024, 1048576/size)/batch+1; i++ {
		exchange(total+i*batch, batch)
	}
	var samples []int64
	if batch == 1 {
		samples = make([]int64, 0, total)
	}
	start := time.Now()
	for done := 0; done < total; {
		n := min(batch, total-done)
		var before time.Time
		if batch == 1 {
			before = time.Now()
		}
		exchange(done, n)
		if batch == 1 {
			samples = append(samples, time.Since(before).Nanoseconds())
		}
		done += n
	}
	elapsed := time.Since(start).Nanoseconds()
	var p50, p99 int64
	if batch == 1 {
		slices.Sort(samples)
		p50, p99 = samples[(total-1)/2], samples[(total*99-1)/100]
	}
	fmt.Println(total, elapsed, p50, p99)
}

func main() {
	options := []nats.Option{nats.NoReconnect()}
	if ca := os.Getenv("NATS_CA_FILE"); ca != "" {
		options = append(options, nats.RootCAs(ca))
	}
	nc, err := nats.Connect("nats://"+os.Getenv("NATS_ADDR"), options...)
	must(err)
	defer nc.Close()
	args := os.Args[1:]
	switch {
	case len(args) == 4 && args[0] == "rpc-parallel":
		parallelRPC(nc, positive(args[1]), positive(args[2]), positive(args[3]))
	case len(args) == 5 && args[0] == "jsbench":
		benchmarkJS(nc, args[1], positive(args[2]), positive(args[3]), positive(args[4]))
	case len(args) == 5 && args[0] == "flow":
		flow(nc, args[1], positive(args[2]), positive(args[3]), positive(args[4]))
	case len(args) == 2 && args[0] == "echo":
		echo(nc, positive(args[1]))
	case len(args) == 4 && (args[0] == "bench" || args[0] == "rpcbench"):
		benchmark(nc, positive(args[1]), positive(args[2]), positive(args[3]), args[0] == "rpcbench")
	case len(args) == 3 && args[0] == "pub":
		data := []byte(args[2])
		if args[2] == "-" {
			data, err = io.ReadAll(os.Stdin)
			must(err)
		}
		must(nc.Publish(args[1], data))
		must(nc.Flush())
	case len(args) == 2 && args[0] == "sub":
		sub := subscribe(nc, args[1])
		fmt.Fprintln(os.Stderr, "Subscribed to", args[1])
		msg, err := sub.NextMsg(5 * time.Second)
		must(err)
		fmt.Printf("%s: %s\n", msg.Subject, msg.Data)
	default:
		log.Fatal("expected bench COUNT SIZE BATCH, pub SUBJECT DATA, or sub SUBJECT")
	}
}
