# Confirm delivery and read back stored data

Publish an order to a stream, acknowledge it, look up its status and retrieve a receipt.

## Sub-features

- STORE-1 — Confirm the order sequence and the consumer acknowledgment.
- STORE-2 — Read the first revision of an order status.
- STORE-3 — Retrieve a stored receipt and compare its bytes.

## How to get to it (user POV)

Use the [CLI walkthrough](../../../../docs/cli.md) or `make cli-demo`. The [executable walkthrough](../../../../tests/quickstart.sh) uses `js stream create`, `js consumer create`, `js pub`, `js fetch --ack`, `kv put`, `kv get`, `obj put` and `obj get`.

## Driving it with the CLI walkthrough

Preconditions: Run [Doctor](../SKILL.md#doctor). Use Bash and a filesystem supporting temporary symbolic links.

- STORE-1 — Run `tests/verify_client.py stores`. Expect `orders.created` at sequence 1. A separate consumer info read must confirm that acknowledgment.
- STORE-2 — The same command must show `order.42 = paid` at revision 1.
- STORE-3 — In that transcript, check `42.txt = order 42 (8 bytes)`.

## Gotchas

Sequence 1 and revision 1 require an empty store. A second run creates its own broker. Compare the returned order ID and message header as well as the publication receipt.
