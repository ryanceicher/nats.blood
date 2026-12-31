// Local driver for nats.go/test/compat_test.go. This is the *other* end of
// the protocol. It issues the same commands to Go and Blood independently,
// then uses nats.go to check state, returned data and discovery responses.
package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"net/http/httptest"
	"os"
	"strconv"
	"time"

	"github.com/nats-io/nats.go"
	js "github.com/nats-io/nats.go/jetstream"
)

var (
	payload = bytes.Repeat([]byte{0, 'a', 255, 13, 10, 1, 'B'}, 54001)
	updated = []byte("second version")
)

func must(err error) {
	if err != nil {
		log.Fatal(err)
	}
}

func require(cond bool, label string) {
	if !cond {
		log.Fatal(label)
	}
}

type command = map[string]any

type peer struct {
	*nats.Conn
	ctx       context.Context
	prefix    string
	which     string
	sourceURL string
}

func (p *peer) request(subj string, payload []byte) *nats.Msg {
	for {
		msg, err := p.RequestWithContext(p.ctx, subj, payload)
		if errors.Is(err, nats.ErrNoResponders) && p.ctx.Err() == nil {
			time.Sleep(5 * time.Millisecond)
			continue
		}
		if err != nil {
			log.Fatalf("request %s: %v", subj, err)
		}
		return msg
	}
}

func (p *peer) step(action string, body command) []byte {
	body["suite"] = "object-store"
	if p.which == "core" {
		body["suite"] = "service"
	}
	body["test"], body["command"] = p.which, action
	data, err := json.Marshal(body)
	must(err)
	return p.request(p.prefix+"."+action, data).Data
}

func (p *peer) watchChange(j js.JetStream, store js.ObjectStore, key string) <-chan string {
	result := make(chan string, 1)
	go func() {
		stream, err := j.Stream(p.ctx, "OBJ_compat")
		must(err)
		for {
			list := stream.ListConsumers(p.ctx)
			ready := false
			for info := range list.Info() {
				// Wait until the initial value has been delivered before
				// replacing it. Updates-only watchers start at the new tail.
				if p.which == "watch-updates" || info.Delivered.Consumer > 0 {
					ready = true
				}
			}
			must(list.Err())
			if ready {
				break
			}
			must(p.ctx.Err())
			time.Sleep(5 * time.Millisecond)
		}
		info, err := store.PutBytes(p.ctx, key, updated)
		must(err)
		result <- info.Digest
	}()
	return result
}

func (p *peer) buckets(j js.JetStream) {
	cfg := js.ObjectStoreConfig{Bucket: "test"}
	args := command{}
	if p.which == "custom-bucket" {
		cfg = js.ObjectStoreConfig{
			Bucket: "portable_2", Description: "interoperability", Storage: js.MemoryStorage,
			Replicas: 1, MaxBytes: 16777216, TTL: time.Minute, Compression: true,
			Metadata: map[string]string{"language": "blood"},
		}
		args["config"] = cfg
	}
	require(len(p.step("create", args)) == 0, "bucket response should be empty")
	store, err := j.ObjectStore(p.ctx, cfg.Bucket)
	must(err)
	status, err := store.Status(p.ctx)
	must(err)
	require(status.Description() == cfg.Description && status.Bucket() == cfg.Bucket &&
		status.Storage() == cfg.Storage && status.Replicas() == 1 && status.TTL() == cfg.TTL &&
		!status.Sealed() && status.IsCompressed() == cfg.Compression, "wrong bucket configuration")
	si, err := j.Stream(p.ctx, "OBJ_"+cfg.Bucket)
	must(err)
	config := si.CachedInfo().Config
	if p.which == "custom-bucket" {
		require(config.Metadata["language"] == "blood" && config.MaxBytes == cfg.MaxBytes, "custom limits or metadata")
	} else {
		require(config.MaxBytes == -1, "default storage limit")
	}
}

func (p *peer) objects() {
	j, err := js.New(p.Conn)
	must(err)
	if p.which == "default-bucket" || p.which == "custom-bucket" {
		p.buckets(j)
		return
	}
	const key = "file with spaces.bin"
	store, err := j.CreateObjectStore(p.ctx, js.ObjectStoreConfig{Bucket: "compat"})
	must(err)
	args := command{"bucket": "compat", "object": key}
	meta := js.ObjectMeta{Name: key, Description: "transfer", Headers: nats.Header{"Color": {"red", "green"}}, Metadata: map[string]string{"version": "1"}}
	if p.which == "put-object" {
		args["url"], args["config"] = p.sourceURL, meta
		require(len(p.step("put", args)) == 0, "put acknowledgment")
		checkObject(p.ctx, store, meta)
		return
	}
	info, err := store.PutBytes(p.ctx, key, payload)
	must(err)
	switch p.which {
	case "get-object", "get-link":
		if p.which == "get-link" {
			_, err = store.AddLink(p.ctx, "alias", info)
			must(err)
			args["object"] = "alias"
		}
		sum := sha256.Sum256(payload)
		require(bytes.Equal(p.step("get", args), sum[:]), "wrong digest for fetched bytes")
	case "put-link":
		args["link_name"] = "alias"
		require(len(p.step("link", args)) == 0, "link acknowledgment")
		data, err := store.GetBytes(p.ctx, "alias")
		must(err)
		link, err := store.GetInfo(p.ctx, "alias")
		must(err)
		require(bytes.Equal(data, payload) && link.Opts != nil && link.Opts.Link != nil &&
			link.Opts.Link.Name == key && link.Opts.Link.Bucket == "compat", "incorrect link")
	case "update-metadata":
		meta.Name = "new name"
		args["config"] = meta
		require(len(p.step("update", args)) == 0, "update acknowledgment")
		checkObject(p.ctx, store, meta)
		_, err = store.GetInfo(p.ctx, key)
		require(errors.Is(err, js.ErrObjectNotFound), "rename left old object")
	case "watch", "watch-updates":
		changed := p.watchChange(j, store, key)
		response := p.step("watch", args)
		expected := <-changed
		if p.which == "watch" {
			expected = info.Digest + "," + expected
		}
		require(string(response) == expected, "watch snapshot or update digest")
	default:
		log.Fatal("unknown case")
	}
}

func checkObject(ctx context.Context, store js.ObjectStore, meta js.ObjectMeta) {
	data, err := store.GetBytes(ctx, meta.Name)
	must(err)
	got, err := store.GetInfo(ctx, meta.Name)
	must(err)
	colors := got.Headers.Values("Color")
	require(bytes.Equal(data, payload) && got.Description == meta.Description && got.Metadata["version"] == "1" &&
		len(colors) == 2 && colors[0] == "red" && colors[1] == "green", "incorrect object metadata or contents")
}

type discovery struct {
	Name, ID, Version string
	Metadata          map[string]string
	Endpoints         []struct {
		Name, Subject string
		Group         string `json:"queue_group"`
		Metadata      map[string]string
		Requests      int `json:"num_requests"`
		Errors        int `json:"num_errors"`
		Data          map[string]string
	}
}

func (p *peer) service() {
	config := command{
		"name": "echo", "version": "1.2.3", "description": "compatibility", "queue_group": "root",
		"metadata": command{"role": "test"},
		"groups":   []command{{"name": "v1", "queue_group": "workers"}},
		"endpoints": []command{
			{"name": "echo", "subject": "copy", "group": "v1", "metadata": command{"method": "copy"}},
			{"name": "faulty", "subject": "bad", "queue_group": "errors"},
		},
	}
	require(len(p.step("start", command{"config": config})) == 0, "start acknowledgment")
	var ping, info, stats discovery
	must(json.Unmarshal(p.request("$SRV.PING.echo", nil).Data, &ping))
	require(ping.ID != "" && ping.Name == "echo" && ping.Version == "1.2.3" && ping.Metadata["role"] == "test", "ping identity")
	must(json.Unmarshal(p.request("$SRV.INFO.echo."+ping.ID, nil).Data, &info))
	require(len(info.Endpoints) == 2 && info.ID == ping.ID, "service endpoints")
	for _, e := range info.Endpoints {
		switch e.Name {
		case "echo":
			require(e.Subject == "v1.copy" && e.Group == "workers" && e.Metadata["method"] == "copy", "group or metadata")
		case "faulty":
			require(e.Subject == "bad" && e.Group == "errors", "queue override")
		default:
			log.Fatal("unknown endpoint")
		}
	}
	require(bytes.Equal(p.request("v1.copy", payload).Data, payload), "echo payload")
	fault := p.request("bad", nil)
	require(fault.Header.Get("Nats-Service-Error-Code") == "500" && fault.Header.Get("Nats-Service-Error") == "handler error", "service error headers")
	must(json.Unmarshal(p.request("$SRV.STATS.echo."+ping.ID, nil).Data, &stats))
	require(len(stats.Endpoints) == 2, "stats endpoints")
	for _, e := range stats.Endpoints {
		expected := 0
		if e.Name == "faulty" {
			expected = 1
		}
		require(e.Requests == 1 && e.Errors == expected && e.Data["endpoint"] == e.Name, "stats for "+e.Name)
	}
	require(len(p.step("stop", command{})) == 0, "stop acknowledgment")
	_, err := p.Request("v1.copy", nil, time.Second)
	require(errors.Is(err, nats.ErrNoResponders), "service still running")
}

func main() {
	log.SetFlags(0)
	if len(os.Args) != 2 {
		log.Fatal("compatibility scenario required")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	conn, err := nats.Connect("nats://"+os.Getenv("NATS_ADDR"), nats.NoReconnect())
	must(err)
	defer conn.Close()
	p := &peer{Conn: conn, ctx: ctx, which: os.Args[1], prefix: "tests.object-store." + os.Args[1]}
	if p.which == "put-object" {
		srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.Method != "GET" || r.URL.Path != "/payload" {
				http.NotFound(w, r)
				return
			}
			w.Header().Set("Content-Length", strconv.Itoa(len(payload)))
			w.Header().Set("Content-Type", "application/octet-stream")
			_, _ = w.Write(payload)
		}))
		defer srv.Close()
		p.sourceURL = srv.URL + "/payload"
	}
	fmt.Println("ready", p.sourceURL)
	if p.which == "core" {
		p.prefix = "tests.service.core"
		p.service()
	} else {
		p.objects()
	}
	must(p.Publish(p.prefix+".pass", nil))
	must(p.Flush())
}
