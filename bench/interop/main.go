// A protocol oracle. Each command exercises an official nats.go API against
// the same disposable server as the Blood integration tests.
package main

import (
	"bytes"
	"fmt"
	"log"
	"os"
	"time"

	"github.com/nats-io/nats.go"
)

func check(err error) {
	if err != nil {
		log.Fatal(err)
	}
}

func require(ok bool, message string) {
	if !ok {
		log.Fatal(message)
	}
}

func serve(nc *nats.Conn) {
	sub, err := nc.QueueSubscribeSync("interop.echo", "go-workers")
	check(err)
	check(nc.Flush())
	fmt.Println("ready")
	m, err := sub.NextMsg(5 * time.Second)
	check(err)
	h := m.Header.Values("Trace")
	require(len(h) == 2 && h[0] == "a" && h[1] == "b", "missing trace values")
	m.Header.Set("From", "go")
	check(m.RespondMsg(&nats.Msg{Data: m.Data, Header: m.Header}))
	check(nc.Flush())
}

func request(nc *nats.Conn) {
	data := bytes.Repeat([]byte{0, 255, 13, 10, 1}, 20000)
	m := nats.NewMsg("interop.echo")
	m.Data = data
	m.Header.Add("Trace", "a")
	m.Header.Add("Trace", "b")
	out, err := nc.RequestMsg(m, 5*time.Second)
	check(err)
	h := out.Header.Values("Trace")
	require(len(h) == 2 && h[0] == "a" && h[1] == "b" && bytes.Equal(data, out.Data), "bad echo")
}

func main() {
	if len(os.Args) < 2 || os.Getenv("NATS_ADDR") == "" {
		log.Fatal("need command and NATS_ADDR")
	}
	nc, err := nats.Connect("nats://"+os.Getenv("NATS_ADDR"), nats.NoReconnect())
	check(err)
	defer nc.Close()
	switch os.Args[1] {
	case "serve":
		serve(nc)
	case "models":
		modelInterop(nc)
	case "serve-micro":
		serveMicro(nc)
	case "client-micro":
		clientMicro(nc)
	case "serve-json", "request-json":
		jsonInterop(nc, os.Args[1])
	case "obj-create", "obj-check":
		objectTest(nc, os.Args[1])
	case "kv-create", "kv-check":
		keyValueTest(nc, os.Args[1])
	case "js-create", "js-check":
		jetStreamTest(nc, os.Args[1])
	case "request":
		request(nc)
	default:
		log.Fatal("unknown interop command")
	}
}
