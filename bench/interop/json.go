package main

import (
	"fmt"
	"github.com/nats-io/nats.go"
	"time"
)

type quoteRequest struct {
	ID    uint64 `json:"id"`
	Text  string `json:"text"`
	Flags []bool `json:"flags"`
}

type quoteReply struct {
	ID     uint64 `json:"id"`
	Result string `json:"result"`
}

func jsonInterop(nc *nats.Conn, mode string) {
	// Exercise the legacy encoder explicitly. Most Go applications can use
	// encoding/json with ordinary Publish and Request instead.
	ec, err := nats.NewEncodedConn(nc, nats.JSON_ENCODER)
	check(err)
	input := quoteRequest{9007199254740993, "Δ <&>\r\n東京", []bool{true, false}}
	if mode == "request-json" {
		var result quoteReply
		check(ec.Request("json.quote", input, &result, 3*time.Second))
		require(result.ID == input.ID && result.Result == input.Text, "bad typed reply")
		return
	}
	sub, err := nc.SubscribeSync("json.quote")
	check(err)
	check(nc.Flush())
	fmt.Println("ready")
	m, err := sub.NextMsg(3 * time.Second)
	check(err)
	var request quoteRequest
	check(ec.Enc.Decode(m.Subject, m.Data, &request))
	require(request.ID == input.ID && request.Text == input.Text && len(request.Flags) == 2 && request.Flags[0] && !request.Flags[1], "bad JSON request")
	check(ec.Publish(m.Reply, quoteReply{request.ID, request.Text}))
	check(ec.Flush())
}
