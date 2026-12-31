package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"log"
	"time"

	"github.com/nats-io/nats.go"
	"github.com/nats-io/nats.go/micro"
)

func serveMicro(nc *nats.Conn) {
	done := make(chan struct{})
	svc, err := micro.AddService(nc, micro.Config{Name: "GoEcho", Version: "2.3.4"})
	check(err)
	defer svc.Stop()
	check(svc.AddEndpoint("echo", micro.HandlerFunc(func(r micro.Request) {
		if string(r.Data()) == "bad" {
			check(r.Error("400", "bad request", []byte("bad")))
			return
		}
		check(r.Respond(r.Data()))
		if string(r.Data()) == "done" {
			close(done)
		}
	}), micro.WithEndpointSubject("go.echo")))
	check(nc.Flush())
	fmt.Println("ready")
	select {
	case <-done:
		check(nc.Flush())
	case <-time.After(6 * time.Second):
		log.Fatal("service timed out")
	}
}

func clientMicro(nc *nats.Conn) {
	control := func(verb micro.Verb, name, id string, into any) {
		subject, err := micro.ControlSubject(verb, name, id)
		check(err)
		m, err := nc.Request(subject, nil, 2*time.Second)
		check(err)
		check(json.Unmarshal(m.Data, into))
	}
	var ping micro.Ping
	control(micro.PingVerb, "", "", &ping)
	require(ping.ID != "" && ping.Name == "Echo" && ping.Version == "1.0.0" && ping.Metadata["language"] == "Blood" && ping.Type == micro.PingResponseType, "Blood ping")
	var info micro.Info
	control(micro.InfoVerb, "Echo", "", &info)
	require(info.ID == ping.ID && len(info.Endpoints) == 2 && info.Type == micro.InfoResponseType, "Blood info")
	require(info.Endpoints[0].QueueGroup == "q" && info.Endpoints[0].Subject == "api.v1.echo" && info.Endpoints[1].QueueGroup == "", "Blood endpoint groups")
	data := bytes.Repeat([]byte{1, 0, 255}, 2000)
	m, err := nc.Request("api.v1.echo", data, 2*time.Second)
	check(err)
	require(bytes.Equal(m.Data, data) && m.Header.Get("From") == "Blood", "Blood service response")
	m, err = nc.Request("api.v1.reject", nil, 2*time.Second)
	check(err)
	require(m.Header.Get(micro.ErrorCodeHeader) == "422" && m.Header.Get(micro.ErrorHeader) == "bad input", "Blood service error")
	var stats micro.Stats
	control(micro.StatsVerb, ping.Name, ping.ID, &stats)
	require(stats.Type == micro.StatsResponseType && len(stats.Endpoints) == 2 && !stats.Started.IsZero(), "Blood stats")
	require(stats.Endpoints[0].NumRequests == 1 && string(stats.Endpoints[0].Data) == "\"custom\"", "Blood custom stats")
	require(stats.Endpoints[1].NumErrors == 1 && stats.Endpoints[1].LastError == "422:bad input", "Blood error stats")
	_, err = nc.Request("api.v1.echo", []byte("done"), 2*time.Second)
	check(err)
}
