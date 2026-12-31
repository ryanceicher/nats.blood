package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"log"
	"slices"
	"sync"
	"time"

	"github.com/nats-io/nats.go"
)

// Each caller issues one synchronous request at a time on the same connection.
// The timed window includes waking callers and ends at the last valid response.
func parallelRPC(nc *nats.Conn, count, size, workers int) {
	if workers > 128 || count < workers || count > 10000000 || size < 8 || size > 1048576/workers {
		log.Fatal("invalid parallel workload")
	}
	warmup := max(workers, min(1024, 1048576/size)+1)
	var ready, finished sync.WaitGroup
	ready.Add(workers)
	finished.Add(workers)
	start := make(chan struct{})
	ends := make([]time.Time, workers)
	samples := make([][]int64, workers)
	must(nc.Flush())
	for id := range workers {
		go func() {
			defer finished.Done()
			data := bytes.Repeat([]byte{'x'}, size)
			latencies := make([]int64, 0, count/workers+1)
			exchange := func(seq int) {
				binary.LittleEndian.PutUint64(data, uint64(seq))
				reply, err := nc.Request("bench.echo", data, 5*time.Second)
				must(err)
				if !bytes.Equal(data, reply.Data) {
					log.Fatal("request response mismatch")
				}
			}
			for i := id; i < warmup; i += workers {
				exchange(count + i)
			}
			ready.Done()
			<-start
			for i := id; i < count; i += workers {
				before := time.Now()
				exchange(i)
				latencies = append(latencies, time.Since(before).Nanoseconds())
			}
			ends[id] = time.Now()
			samples[id] = latencies
		}()
	}
	ready.Wait()
	begin := time.Now()
	close(start)
	finished.Wait()
	var elapsed int64
	all := make([]int64, 0, count)
	for id := range workers {
		elapsed = max(elapsed, ends[id].Sub(begin).Nanoseconds())
		all = append(all, samples[id]...)
	}
	if len(all) != count {
		log.Fatal("missing parallel samples")
	}
	slices.Sort(all)
	fmt.Println(count, elapsed, all[(count-1)/2], all[(count*99-1)/100])
}
