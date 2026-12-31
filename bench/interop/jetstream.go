package main

import (
	"bytes"
	"context"
	"time"

	"github.com/nats-io/nats.go"
	"github.com/nats-io/nats.go/jetstream"
)

func jetStreamTest(nc *nats.Conn, cmd string) {
	js, err := jetstream.New(nc)
	check(err)
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	data := []byte{0, 255, 13, 10, 65}
	if cmd == "js-create" {
		s, err := js.CreateStream(ctx, jetstream.StreamConfig{
			Name: "ORDERS", Subjects: []string{"orders.>"},
			Storage: jetstream.FileStorage, AllowDirect: true,
			Metadata: map[string]string{"source": "go"},
		})
		check(err)
		_, err = s.CreateConsumer(ctx, jetstream.ConsumerConfig{
			Durable: "durable", AckPolicy: jetstream.AckExplicitPolicy,
			FilterSubject: "orders.*",
		})
		check(err)
		m := nats.NewMsg("orders.go")
		m.Data = data
		m.Header.Add("Tag", "a")
		m.Header.Add("Tag", "b")
		ack, err := js.PublishMsg(ctx, m, jetstream.WithMsgID("go-id"))
		check(err)
		require(ack.Sequence == 1, "Go first sequence")
		return
	}
	s, err := js.Stream(ctx, "ORDERS")
	check(err)
	consumer, err := s.Consumer(ctx, "durable")
	check(err)
	info, err := consumer.Info(ctx)
	check(err)
	require(info.AckFloor.Stream == 1 && info.NumPending == 1, "consumer offset after Blood")
	m, err := consumer.Next(jetstream.FetchMaxWait(2 * time.Second))
	check(err)
	require(bytes.Equal(m.Data(), data) && m.Subject() == "orders.blood", "Blood binary publication")
	require(m.Headers().Get("Language") == "Blood" && len(m.Headers().Values("Tag")) == 2, "Blood headers")
	check(m.DoubleAck(ctx))
	ack, err := js.Publish(ctx, m.Subject(), m.Data(), jetstream.WithMsgID("blood-id"))
	check(err)
	require(ack.Duplicate && ack.Sequence == 2, "cross-language deduplication")
	_, err = js.Publish(ctx, "orders.go", []byte("last"), jetstream.WithExpectLastSequence(2))
	check(err)
	other, err := js.Consumer(ctx, "ORDERS", "from-blood")
	check(err)
	m, err = other.Next(jetstream.FetchMaxWait(2 * time.Second))
	check(err)
	require(string(m.Data()) == "last", "consumer created by Blood")
	check(m.DoubleAck(ctx))
}
