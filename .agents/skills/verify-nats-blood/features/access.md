# Handle refusals and verify peer identity

A requester sees a specific error when nobody is listening. Access checks distinguish a rejected password, a mismatched server name and a missing client certificate.

## Sub-features

- ERR-1 — Distinguish a missing responder from a connection failure.
- AUTH-1 — Connect with disposable credentials and reject the wrong password.
- TLS-1 — Check a trusted server identity and reject a wrong name.
- TLS-2 — Require a matching client certificate and private key.

## How to get to it (user POV)

Use `NATS_JSON=1 ./nats req nobody query` to inspect errors. Use `./nats info` or `./nats demo` with the [connection options](../../../../docs/cli.md) for user credentials, trusted roots and client identity.

## Driving it with temporary credentials

Preconditions: Run [Doctor](../SKILL.md#doctor) with OpenSSL available. The fixtures create their own keys.

- ERR-1 — Run `tests/verify_client.py access`. The inner request must exit 1 with `NoResponders` and status 503.
- AUTH-1 — The same drive must pass `test_userpass` for both outcomes without exposing the password.
- TLS-1 — Check `test_required_and_peer_identity` for a trusted connection and rejection of an unrelated name.
- TLS-2 — Check `test_mutual_authentication` for rejection without a certificate, delivery with a valid pair and rejection with a mismatched key.

## Gotchas

Read JSON failures from the last stderr line. The driver exits zero only when the expected negative cases and the successful connections agree. Never substitute production credentials or publish key material.
