package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"log"
	"reflect"
	"strings"
	"time"

	"github.com/nats-io/nats.go"
	js "github.com/nats-io/nats.go/jetstream"
)

// Exercise the official JSON types without asking a broker to accept
// mutually exclusive settings together. Live configuration tests are separate.
type models struct {
	Account  js.AccountInfo           `json:"account"`
	Stream   js.StreamInfo            `json:"stream"`
	Consumer js.ConsumerResetResponse `json:"consumer"`
	Ordered  js.OrderedConsumerConfig `json:"ordered"`
	Pause    js.ConsumerPauseResponse `json:"pause"`
	Purge    js.StreamPurgeRequest    `json:"purge"`
	KV       js.KeyValueConfig        `json:"kv"`
	Store    js.ObjectStoreConfig     `json:"store"`
	Object   js.ObjectInfo            `json:"object"`
	Ack      js.PubAck                `json:"ack"`
}

func fillModel(v reflect.Value, variant int, name string) {
	t := v.Type()
	if t == reflect.TypeOf(time.Time{}) {
		v.Set(reflect.ValueOf(time.Date(2025, 3, 4, 5, 6, variant, 123456789, time.UTC)))
		return
	}
	if _, ok := v.Interface().(json.Marshaler); ok && (v.CanInt() || v.CanUint()) {
		// Use every valid enum encoding, including non-zero first values.
		var values []reflect.Value
		for n := 0; n <= 8; n++ {
			x := reflect.ValueOf(n).Convert(t)
			if _, err := json.Marshal(x.Interface()); err == nil {
				values = append(values, x)
			}
		}
		require(len(values) != 0, "unknown JSON enum "+t.Name())
		v.Set(values[variant%len(values)])
		return
	}
	switch v.Kind() {
	case reflect.Pointer:
		v.Set(reflect.New(t.Elem()))
		fillModel(v.Elem(), variant, name)
	case reflect.Struct:
		for i := 0; i < v.NumField(); i++ {
			f := t.Field(i)
			tag := strings.Split(f.Tag.Get("json"), ",")[0]
			if f.IsExported() && tag != "-" && (tag != "" || f.Anonymous) {
				fillModel(v.Field(i), variant, f.Name)
			}
		}
	case reflect.Map:
		v.Set(reflect.MakeMap(t))
		elem := reflect.New(t.Elem()).Elem()
		fillModel(elem, variant, name)
		v.SetMapIndex(reflect.ValueOf("Δ.key"), elem)
	case reflect.Slice:
		v.Set(reflect.MakeSlice(t, 2, 2))
		for i := 0; i < 2; i++ {
			fillModel(v.Index(i), variant+i, name)
		}
	case reflect.String:
		v.SetString(fmt.Sprintf("%s-Δ<&>-%d", name, variant))
	case reflect.Bool:
		v.SetBool(variant%2 == 0)
	case reflect.Int64:
		v.SetInt(9007199254740993 + int64(variant))
	case reflect.Uint64:
		v.SetUint(18446744073709551615 - uint64(variant))
	case reflect.Int, reflect.Int8, reflect.Int16, reflect.Int32:
		v.SetInt(int64(7 + variant))
	case reflect.Uint, reflect.Uint8, reflect.Uint16, reflect.Uint32:
		v.SetUint(uint64(11 + variant))
	default:
		log.Fatalf("add a fixture for %s.%s", name, t)
	}
}

func modelInterop(nc *nats.Conn) {
	for i := 0; i < 6; i++ {
		var in, out models
		fillModel(reflect.ValueOf(&in).Elem(), i, "models")
		data, err := json.Marshal(in)
		check(err)
		msg, err := nc.Request("models", data, 5*time.Second)
		check(err)
		check(json.Unmarshal(msg.Data, &out))
		again, err := json.Marshal(out)
		check(err)
		if !bytes.Equal(data, again) {
			at := 0
			for at < min(len(data), len(again)) && data[at] == again[at] {
				at++
			}
			begin := max(0, at-55)
			log.Fatalf("model variant %d changed at byte %d\nwant %.140s\n got %.140s", i, at, data[begin:], again[begin:])
		}
	}
}
