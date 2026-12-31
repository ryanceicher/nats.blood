# Exchange messages with nats.go

Publishers and subscribers in Blood and Go can exchange long payloads and preserve repeated headers on replies.

## Sub-features

- GO-1 — Publish in each language and receive in the other.
- GO-2 — Send a binary Blood request to a Go responder.
- GO-3 — Echo a Go request from a Blood queue worker.

## How to get to it (user POV)

Use `./nats sub 'interop.*'` and `./nats pub interop.data -` with the Go publisher or subscriber. Use `./nats req interop.echo - Trace:a Trace:b` with the Go responder or `./nats reply interop.echo --echo 1 workers` with the Go requester. The [Go fixture](../../../../bench/interop/main.go) uses the official client.

## Driving it with the two client binaries

Preconditions: Run [Doctor](../SKILL.md#doctor) with both `bench/bin/go-nats` and `bench/bin/interop` built.

- GO-1 — Run `tests/verify_client.py interop`. Expect both `Blood -> Go` and `Go -> Blood` with UTF-8, CRLF and a payload over 64 KiB.
- GO-2 — In the same run, `test_blood_request_go_reply` must pass after checking the bytes and the Go response header.
- GO-3 — Check `test_go_request_blood_reply` for the opposite direction, including both Trace values.

## Gotchas

Piped binary data can contain zero bytes. Compare the bytes directly. A successful request in one direction gives no coverage of the reverse path.
