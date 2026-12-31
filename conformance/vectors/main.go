// Offline generator for the conformance wire samples. No client, network or
// upstream test code is invoked by the Blood tests.
package main

import (
	"bytes"
	"encoding/json"
	"os"

	"github.com/nats-io/nats.go/encoders/builtin"
	pb "github.com/nats-io/nats.go/encoders/protobuf/testdata"
	"google.golang.org/protobuf/proto"
)

type person struct {
	Name     string
	Address  string
	Age      int
	Children map[string]*person
	Assets   map[string]uint
}
type Request struct{ Name string }
type Person struct {
	Name string
	Age  int
}

func gob(v any) []byte {
	b, err := (&builtin.GobEncoder{}).Encode("foo", v)
	if err != nil {
		panic(err)
	}
	return b
}

func protobuf(v *pb.Person) []byte {
	b, err := (proto.MarshalOptions{Deterministic: true}).Marshal(v)
	if err != nil {
		panic(err)
	}
	return b
}

// Gob encodes maps in unspecified iteration order. Pick the encoding
// with both two-entry maps in lexical key order for reproducible samples.
func ordered(p *person) []byte {
	for range 1000 {
		b := gob(p)
		if bytes.Index(b, []byte("meg")) < bytes.Index(b, []byte("sam")) &&
			bytes.Index(b, []byte("car")) < bytes.Index(b, []byte("house")) {
			return b
		}
	}
	panic("could not obtain sorted Gob sample")
}

func main() {
	const addr = "140 New Montgomery St"
	p := &person{Name: "derek", Address: addr, Age: 22, Children: map[string]*person{
		"meg": {Name: "meg", Address: addr, Age: 17},
		"sam": {Name: "sam", Address: addr, Age: 19},
	}, Assets: map[string]uint{"house": 1000, "car": 100}}
	pp := &pb.Person{Name: "derek", Address: addr, Age: 22, Children: map[string]*pb.Person{
		"meg": {Name: "meg", Address: addr, Age: 17},
		"sam": {Name: "sam", Address: addr, Age: 19},
	}}
	samples := map[string][]byte{}
	samples["GOB_INT"] = gob(22)
	samples["GOB_STRING"] = gob("Hello World!")
	samples["GOB_PERSON"] = ordered(p)
	samples["GOB_REQUEST"] = gob(&Request{"meg"})
	samples["GOB_REPLY"] = gob(&Person{"meg", 21})
	samples["PB_PERSON"] = protobuf(pp)
	samples["PB_NIL_REPLY"] = protobuf(&pb.Person{Name: "Anatolii", Age: 25, Address: "Ukraine, Nikolaev"})
	samples["PB_NAMED"] = protobuf(&pb.Person{Name: "Anatolii"})
	samples["PB_REQUEST"] = protobuf(&pb.Person{Name: "Ivan"})
	samples["PB_REPLY"] = protobuf(&pb.Person{Name: "Kozlovic"})
	out := json.NewEncoder(os.Stdout)
	out.SetIndent("", "  ")
	if err := out.Encode(samples); err != nil {
		panic(err)
	}
}
