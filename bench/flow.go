// A separate process using nats.go is the other end of a directional
// transfer. Both clients meet the same peer and the same group barrier.
package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"log"
	"time"

	"github.com/nats-io/nats.go"
)

func flow(nc *nats.Conn, mode string, total, size, batch int) {
	if total > 100000000 || size < 8 || size > 1048576 || batch > 4096 || size*batch > 1048576 {
		log.Fatal("invalid flow workload")
	}
	const payload = "bench.flow.data"
	const control = "bench.flow.control"
	subject := payload
	if mode == "subscriber" {
		subject = control
	} else if mode != "publisher" {
		log.Fatal("expected publisher or subscriber")
	}
	sub := subscribe(nc, subject)
	data := bytes.Repeat([]byte{'x'}, size)
	receive := func(want []byte) {
		msg, err := sub.NextMsg(5 * time.Second)
		must(err)
		if msg.Subject != subject || !bytes.Equal(msg.Data, want) {
			log.Fatal("incorrect flow sequence or payload")
		}
	}
	phase := func(first, count int) {
		for done := 0; done < count; done += batch {
			start := first + done
			end := start + min(batch, count-done)
			if mode == "subscriber" {
				binary.LittleEndian.PutUint64(data, uint64(start))
				receive(data[:8])
			}
			for i := start; i < end; i++ {
				binary.LittleEndian.PutUint64(data, uint64(i))
				if mode == "publisher" {
					receive(data)
				} else {
					must(nc.Publish(payload, data))
				}
			}
			if mode == "publisher" {
				must(nc.Publish(control, data[:8]))
			}
		}
	}
	fmt.Println("ready")
	phase(total, min(1024, 1048576/size)+1)
	phase(0, total)
	must(nc.Flush())
}
