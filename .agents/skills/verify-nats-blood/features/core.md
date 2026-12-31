# Publish, subscribe and request a reply

A subscriber can receive an order on a wildcard subject. A caller can send work to a queue responder and read its reply.

## Sub-features

- CORE-1 — Receive one matching order through a wildcard subscription.
- CORE-2 — Get an echo from a member of the workers group.
- CORE-3 — Exercise the [public client API](../../../../docs/client.md) against a real server.

## How to get to it (user POV)

Use `./nats sub 'orders.*' 1` with `./nats pub orders.created 42`. Pair `./nats reply work.echo --echo 1 workers` with `NATS_RAW=1 ./nats req work.echo hello`. The [client examples](../../../../examples/README.md) show the Blood entry points.

## Driving it with the loopback CLI

Preconditions: Run [Doctor](../SKILL.md#doctor) and build the verification executable.

- CORE-1 — Run `tests/verify_client.py core`. Expect the subscriber to print `orders.created: 42`.
- CORE-2 — The same command must return exactly `hello` from the responder.
- CORE-3 — Check that `test_public_api` passes in the same transcript.

## Gotchas

Wait for subscription confirmation before publishing. A successful publish alone does not establish delivery. One responder proves a reply, not load distribution among workers.
