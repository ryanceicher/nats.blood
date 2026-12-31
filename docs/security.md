# Secure connections

Use an explicit `tls://` or `wss://` URL when the broker is outside a trusted development environment. TCP on port 4222 is the default. The `nats://` scheme can upgrade when a server requires TLS, but a plain connection can otherwise send a password, bearer token or message in clear text. For HTTP authentication headers, use `wss://`.

The [Blood 0.0.28 release](https://github.com/anomalyco/blood/releases/tag/v0.0.28) describes its crypto and TLS bindings as pre-alpha and unaudited. This client uses the same static AWS-LC libraries with its own native adapter. It has had no independent security audit. Do not use it in production.

## Server identity

- Set `Options.tls.enabled` or use a secure URL to require encryption. Any TLS option requires it across the connection pool. Set `handshake_first` only for a server configured to start TLS before sending INFO. See [NATS TLS configuration](https://docs.nats.io/learn/security/encryption).
- The pool keeps its TLS requirement when you call `set_server_pool`, even if the first seed never answered. A replacement URL with a plain scheme cannot disable it. A TCP connection must stay on TCP, and a WebSocket connection must stay on WebSocket. See the [startup recovery test](../tests/test_tls.py).
- By default, Blood's `std.sys.TlsRoots` supplies trust anchors. Linux reads the host PEM bundle. [Windows](windows.md) reads the OS root store. The adapter checks the selected chain against any OS distrust entries Blood returns, including intermediate and leaf certificates. A missing or unusable system store fails closed.
- For custom trust, set `ca_file` or `ca_files` (CLI `NATS_CA_FILE` or `NATS_CA_FILES`). These files replace the host trust policy. The adapter ignores `SSL_CERT_FILE`, `SSL_CERT_DIR` and `OPENSSL_CONF`. Empty and unreadable files fail the connection. For mutual TLS provide both `cert_file` (leaf first, then intermediates) and `key_file` (unencrypted PEM). Protect access to these files.
- The server must present a trusted certificate with a matching DNS or IP **subject alternative name**. A common name alone is insufficient. The minimum version is TLS 1.2. Set `require_tls13` for TLS 1.3.
- Leave `server_name` empty for the endpoint name. For a tunnel or a fixed IP address, set it to **one** expected DNS name or IP literal. Use ASCII DNS labels, including A-labels for internationalized names. A final root dot is removed. Omit schemes, ports, brackets and wildcard patterns. A name override applies to every server in the pool. Only use it when the same identity is appropriate for all of them.
- The [AWS-LC adapter](../lib/native/tls.c) verifies the chain and the requested identity before sending NATS credentials. It rejects CA certificates as broker leaves. A certificate wildcard can match one complete leftmost DNS label. The client sends SNI for DNS names and omits it for IP literals. See [RFC 9525](https://www.rfc-editor.org/rfc/rfc9525.html).
- Inspect the negotiated protocol, cipher and leaf fingerprint with `tls_state`. A fingerprint is diagnostic information. It does not replace the trust checks. Applications that require specific revocation or pinning policies should evaluate those requirements separately.

## Authentication and rotation

Use a single authentication method per endpoint. The [identity options](../lib/security/credentials.blood) and the [CLI settings](cli.md) support the following choices.

| Source | Library setting | CLI setting |
| --- | --- | --- |
| User and password | `Options.user` and `password` | `NATS_USER` and `NATS_PASSWORD` |
| Token read on each handshake | `Identity.TokenFile` | `NATS_TOKEN_FILE` |
| Combined credentials | `Identity.Credentials` | `NATS_CREDS` |
| Separate JWT and seed | `Identity.Files` | `NATS_CREDS` and `NATS_NKEY` |
| User seed | `Identity.SeedFile` | `NATS_NKEY` |

Prefer restricted files or scoped application providers over secrets in URLs, source code, environment variables or command arguments. URL credentials can override a configured login on that endpoint. The [file providers](../lib/security/login.blood) reread credentials at connection time. Replace files atomically and reconnect to pick up the new material. For a client certificate and key, coordinate their replacement so that readers always observe a matching pair.

Applications can provide [a login or signer](../integration/auth_scenarios.blood) and [endpoint-specific TLS material](../integration/tls_scenarios.blood). Keep the provider installed throughout recovery. Give external secret providers a deadline. Clear caller-owned key buffers when finished. Some values, including token strings, may remain in memory. Do not treat this package as providing guaranteed memory erasure.

### Rehearse a certificate rotation

A [server reload](https://docs.nats.io/learn/deployment/config-management) can change the certificate used on the next handshake. Test that handshake explicitly. An open connection may still be using the original TLS session.

1. Make both trust roots available during a planned CA transition. Stage matching certificate and key files together. Verify which trust roots the broker accepts for client certificates as well.
2. Validate the broker configuration and reload it on one node. Test a fresh connection using the new credentials and the expected server name. Check `tls_state` or `SharedClient.snapshot().tls` for the expected leaf fingerprint.
3. Confirm that the application can reconnect, restore subscriptions and exchange messages. Deliveries sent during a Core subscription outage can be lost. Plan for retries and duplicate processing of unconfirmed JetStream operations.
4. Retire the old credentials and trust roots after all peers have switched. Confirm the new path still works and the retired identities are rejected.

The [live rotation test](../tests/test_tls.py) uses two ephemeral CAs and a local server that requires client certificates. It deliberately changes both trust roots in one step to detect stale files. The [Blood scenario](../integration/tls_scenarios.blood) verifies the old session, forces a new handshake on each client and checks traffic in both directions. Replacing a directory link keeps the configured paths stable. The client reads the files separately, so avoid swapping links during a handshake.

## Discovery and diagnostics

A trusted broker can advertise cluster peers. The client discards userinfo in advertised addresses, but discovery can carry the existing authentication configuration to new endpoints. Use `ignore_discovered` to limit dials to configured seeds. The CLI setting is `NATS_IGNORE_DISCOVERED=1`. Configure a restricted NATS account with only the subjects, inboxes and JetStream operations the application needs. See [NATS authorization](https://docs.nats.io/running-a-nats-service/configuration/securing_nats/authorization).

`connected_url`, `servers` and `server_pool` omit URL credentials. The explicit `connected_url_with_userinfo` accessor returns secrets. Treat server diagnostics, subjects, user-supplied headers, payloads and trace callbacks as potentially sensitive. Log error categories and numeric status codes by default. Follow [OWASP's logging guidance](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) when including external text. The [CLI display rules](cli.md#terminal-display-and-redirection) apply to human output only. Application code receives the original message and headers. Never attach live credentials, full environments, private keys, crash dumps or unsanitized traffic captures to an issue.
