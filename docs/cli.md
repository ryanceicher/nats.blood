# Using the Blood CLI

This repository includes its own development CLI. Its commands and settings differ from the [NATS CLI](https://github.com/nats-io/natscli). Run `make build` from the workspace and call `./nats`. The default broker is `nats://127.0.0.1:4222`. `make server-js` runs a temporary broker for local experiments, and `make server` runs Core only. Use a disposable broker for the examples below. The CLI acts on the server selected by your environment.

Running `./nats` with no arguments prints help without contacting a server. Use `./nats demo` to send a greeting. `--help` and `--version` write to stdout. Use `./nats bench --help` for the benchmark commands. [The benchmark runner](benchmarks.md#compare-blood-with-async-nats) supplies the peer needed by the request, publisher and subscriber tests. The CLI sends diagnostics and optional headers to stderr.

Command names, argument counts, numeric arguments and Core header syntax are checked before dialing or consuming stdin. Run `./nats sub --help` or `./nats js stream --help` without a broker. A payload of `--help` is literal. The CLI reads payloads, JSON and files during execution. Broker-side validation can still fail after connecting. Check the exit code before using the output.

## Try a JetStream order

Run `make cli-demo` to try this [walkthrough](../tests/quickstart.sh) against a temporary server. It verifies an order, acknowledgment, payment status and receipt, then removes its test data.

For a manual run, use `make build`, then start `make server-js` from the checkout. **Stopping that server discards its store.** In a second terminal, run the commands below in the checkout with `NATS_ADDR` and `NATS_URL` unset. Use a fresh development broker because the commands create streams and buckets.

```sh
./nats info
./nats demo
./nats js stream create ORDERS 'orders.>'
./nats js consumer create ORDERS worker
./nats js pub orders.created '{"id":42}' 'Nats-Msg-Id:order-42'
NATS_JSON=1 ./nats js fetch ORDERS worker 1 --ack

./nats kv create STATUS 5
./nats kv put STATUS order.42 paid
NATS_RAW=1 ./nats kv get STATUS order.42
printf '\n'

./nats obj create RECEIPTS
printf 'order 42' | ./nats obj put RECEIPTS 42.txt -
./nats obj get RECEIPTS 42.txt -
```

## Request/reply and subscriptions

With the server running, start a responder in one terminal and wait for the subscription confirmation on stderr.

```sh
./nats reply work.echo --echo 2 workers
```

Use a second terminal for the requests. The first command sends two values for the same header.

```sh
NATS_SHOW_HEADERS=1 ./nats req work.echo hello 'Trace:one' 'Trace:two'
printf 'line one\r\nline two' | NATS_RAW=1 ./nats req work.echo -
```

- `sub 'orders.*' 10 workers` reads ten messages as a member of a queue group. Omit `workers` to fan out, or omit the count and queue to read one message. `sub` and `reply` wait for their requested message count.
- During startup, a delivery can precede the server's subscription confirmation. If the pending queue overflows before that confirmation, `sub` and `reply` report `SlowConsumer` and a drop count. They exit without printing or replying to an incomplete initial batch.
- `pub orders.created -` sends stdin and flushes. `req` waits for one reply. `many` collects replies until a configured limit, idle interval or overall timeout. A Core flush confirms server processing of earlier commands. It gives no guarantee of subscriber completion or persistence.
- `micro ping`, `micro info NAME` and `micro stats NAME ID` query instances that implement the [service protocol](../lib/service). A plain echo responder only answers its configured subject.
- `NATS_RAW=1` removes the subject prefix and trailing newline from message output. Multiple bodies are concatenated without a delimiter. Use one response per invocation when the boundaries matter.

### Input limits

For `pub`, `req`, `many` and `js pub` the CLI subtracts the encoded headers from the smaller of the server limit and `NATS_MAX_PAYLOAD`. KV writes also account for the initial revision header. With `-` as the payload, the CLI [reads at most one byte past the remaining limit](../tests/test_stdin.py). On overflow it exits with a `MaxPayload` error without waiting for the input pipe to close. Exactly at the limit, it needs EOF to distinguish an exact fit from overflow. Object Store uploads stream in separate chunks.

## Terminal display and redirection

When stdout is a terminal, the CLI [escapes control characters and invalid UTF-8](../cli/display.blood) in message bodies and streamed object downloads. For example, a newline in a message appears as `\n`. Printable Unicode is preserved across chunks. Redirect output to a pipe or file to keep the payload bytes unchanged. Use `NATS_RAW=1` for message bytes without the subject or trailing newline. Raw mode also disables terminal escaping, so avoid sending untrusted binary data to a terminal in this mode.

Connection summaries, displayed headers and diagnostics escape control characters even when redirected. CLI error descriptions are limited to 8 KiB of input before escaping. Use JSON Lines to preserve structured fields exactly.

## Machine-readable output

Use `NATS_JSON=1` to process messages as [JSON Lines](https://jsonlines.org/). Each delivery produces one UTF-8 object and a newline. Empty messages and embedded line breaks retain their boundaries. Use a base64 decoder to recover the original bytes.

```sh
NATS_JSON=1 ./nats info
NATS_JSON=1 ./nats rtt
NATS_JSON=1 ./nats demo
NATS_JSON=1 ./nats sub 'orders.*' 10 > deliveries.jsonl
```

The demo emits this record.

```json
{"subject":"hello.blood","reply":"","status":0,"description":"","headers":[],"data_base64":"SGVsbG8gZnJvbSBCbG9vZCE="}
```

- `demo`, `sub`, `req`, `many` and `js fetch` include the subject, reply subject, numeric status, description, an ordered `headers` array and `data_base64`. Each header has `name` and `value` fields. Repeated names and original case are preserved. Zero status means there was no protocol status code.
- `js get` and `js last` add the stored `seq` and `time`. `js fetch --ack` waits for confirmation after writing each record. A record may already be on stdout if acknowledgment fails.
- `info` emits a credential-free connection URL, server identity, capabilities and transport details. `mptcp` is `null` if unknown. `rtt` reports an integer `rtt_ns`.
- Commands with their own output formats keep those formats, including KV entries, management responses, Object Store bytes and benchmarks. Avoid enabling both `NATS_JSON` and `NATS_RAW`. The CLI rejects the combination before connecting.
- Headers, reply subjects and base64 payloads can contain sensitive data. Protect saved output. With a pipe, check the exit status as well as each record. For example, in Bash, use `set -o pipefail`.

### Handling a failed command

With `NATS_JSON=1`, check the process exit status. On a handled failure the CLI exits with status 1 and writes an `error` object on the **last line of stderr**. Earlier stderr lines can include subscription notices or displayed headers. Keep stderr separate from stdout, which can already contain successful deliveries.

For example, `NATS_JSON=1 ./nats req nobody query` against a local broker without responders produces a diagnostic like this.

```json
{"error":{"source":"nats","kind":"NoResponders","message":"no responders available for request","truncated":false,"code":503,"err_code":0,"sid":0}}
```

For `source` equal to `nats`, branch on [`kind`](types.md#errorkind), the status `code` and the JetStream `err_code`. The subscription ID is `sid`. Numeric fields are zero when unavailable. For `source` equal to `io`, `kind` is the Blood I/O category, for example `BrokenPipe`. Handle `NotPermitted` as well as `Denied` when checking for permission failures. The display `message` escapes controls and `truncated` flags a diagnostic over 8 KiB. Messages can include server-supplied text. Avoid logging sensitive data or treating the wording as a stable identifier.

A malformed `NATS_JSON` setting itself uses text diagnostics. A process killed by a signal or unable to write stderr can exit without a diagnostic. See [recovering from an error](client.md#recovering-from-an-error).

## JetStream

Stream and consumer configuration accepts the server's JSON field names. Time fields in configuration JSON use nanoseconds. CLI variables ending in `_MS` use milliseconds.

```sh
./nats js stream config create '{"name":"AUDIT","subjects":["audit.*"],"allow_atomic":true}'
./nats js atomic AUDIT '[{"subject":"audit.in","data":"received"},{"subject":"audit.out","base64":"AAEC"}]'
./nats js consumer create AUDIT auditor 'audit.in'
./nats js fetch AUDIT auditor 1 --ack
./nats js stream info AUDIT
./nats js api STREAM.NAMES '{}'
```

`--ack` requests a server-confirmed acknowledgment for each printed delivery. Without it, an explicit-ack consumer can redeliver. `--no-wait` ends when the currently available batch is exhausted. Use `js api` for extension requests. Only use mutation subjects you intend to execute.

### Back up and restore a file stream

```sh
./nats js stream backup AUDIT ./audit.snap
NATS_ADDR=127.0.0.1:4223 ./nats js stream restore ./audit.snap
```

The second command assumes a **separate** JetStream server on port 4223 with no stream named AUDIT. Backup creates two private files, the raw server snapshot and `audit.snap.json` with stream configuration, state, length and SHA-256. Keep them together. Snapshot creation asks the server to check the messages. Consumers are included unless `--no-consumers` is given. Existing files and existing streams are never automatically replaced.

The CLI reads the archive twice through the same descriptor. It verifies the file before requesting restore, then checks the stream again during transfer. Use trusted archives and manifests. An unkeyed digest detects corruption but does not authenticate the sender. This sidecar is specific to this client. The [server snapshot protocol](https://github.com/nats-io/nats-server/blob/v2.15.4/server/jetstream_api.go#L616-L662) supplies the data. A timeout during the final response leaves the result uncertain. Inspect the destination before retrying.

## Key Value and Object Store

```sh
./nats kv create WORK 5
./nats kv add WORK job.1 queued
./nats kv update WORK job.1 1 started
./nats kv history WORK job.1
./nats kv keys WORK 'job.*'
./nats obj create FILES
printf 'contents' | ./nats obj put FILES readme -
./nats obj stat FILES readme
./nats obj get FILES readme -
```

Use the actual returned revision for `kv update`. The value `1` assumes a new bucket. `kv delete` writes a deletion marker, `kv purge` also removes older values. `obj get BUCKET NAME PATH` replaces PATH **only after** verifying the download, syncing and closing a temporary sibling file. Streaming to stdout can emit provisional bytes before a later failure. Check the process exit status. The CLI packs stdin into 64 KiB chunks where the server permits. File uploads and the library default to 128 KiB.

## Environment reference

The [option parser](../cli/options.blood) reads the following values for CLI invocations. The library accepts explicit `Options`. It never implicitly imports these settings. Boolean switches accept `1`, `0`, `true` and `false` (case-insensitive). An unset switch is off. Empty or unknown values are errors. The CLI validates connection and output switches before opening a socket. When experimenting with credentials, prefer scoped configuration and credential files. See [NATS credentials](https://docs.nats.io/using-nats/developer/connecting/creds) and [TLS](https://docs.nats.io/learn/security/encryption).

| Variables | Behavior |
| --- | --- |
| `NATS_ADDR`, `NATS_URL` | Address, URL or comma-separated seed list. `NATS_ADDR` takes precedence. TCP and WebSocket URLs must be in separate pools. |
| `NATS_NAME`, `NATS_INBOX_PREFIX` | Defaults to `blood-nats` and `_INBOX`. |
| `NATS_USER`, `NATS_PASSWORD` | Username and optional password. |
| `NATS_TOKEN`, `NATS_TOKEN_FILE` | Choose a token or a file read at connection time. |
| `NATS_CREDS`, `NATS_NKEY` | Combined credentials file, standalone seed file, or a JWT file and a seed file when both are set. Choose a single authentication method. |
| `NATS_TLS`, `NATS_TLS_FIRST`, `NATS_TLS_13` | Require TLS, negotiate before INFO, or require TLS 1.3. Any configured TLS option requires encryption. TLS verifies the peer. |
| `NATS_CA_FILE`, `NATS_CA_FILES` | A PEM trust file or a JSON array of paths for a custom root set. |
| `NATS_CERT_FILE`, `NATS_KEY_FILE`, `NATS_TLS_NAME` | Client certificate chain and matching private key, optional server identity override. |
| `NATS_WS_PATH`, `NATS_WS_HEADERS`, `NATS_WS_COMPRESSION` | Proxy path, JSON object of string headers and permessage-deflate negotiation for `ws://` or `wss://`. |
| `NATS_MPTCP` | Opt into Linux Multipath TCP, with TCP fallback. `info` reports the negotiated state when known. |
| `NATS_PEDANTIC`, `NATS_VERBOSE`, `NATS_NO_ECHO`, `NATS_LEGACY_REQUESTS` | Server checks, command confirmations, suppressing echo, individual request inboxes. |
| `NATS_CONNECT_TIMEOUT_MS`, `NATS_TIMEOUT_MS`, `NATS_WRITE_TIMEOUT_MS` | Defaults of 2000, 5000 and 5000. Multi-reply collection uses a 1000 ms overall default. |
| `NATS_PING_INTERVAL_MS`, `NATS_MAX_PINGS` | 120000 and 2. Set the interval to 0 to disable client-initiated heartbeats. |
| `NATS_READ_BUFFER`, `NATS_WRITE_BUFFER`, `NATS_MAX_PAYLOAD` | 65536, 32768, 67108864 bytes. A zero write threshold sends immediately. The broker may advertise a lower payload limit. |
| `NATS_PENDING_MESSAGES`, `NATS_PENDING_BYTES` | 65536 messages and 64 MiB per ordinary subscription. Zero disables that limit. |
| `NATS_MAX_PENDING_MEMORY` | Estimated memory budget for all pending delivery queues on this connection, in bytes. Defaults to 256 MiB. Zero disables the aggregate limit. |
| `NATS_MAX_RECONNECT`, `NATS_RECONNECT_BUFFER` | CLI defaults to 0 attempts, library defaults to 60 per server. Disconnected publications have an 8 MiB budget when reconnect is enabled. |
| `NATS_RECONNECT_WAIT_MS`, `NATS_RECONNECT_JITTER_MS`, `NATS_RECONNECT_TLS_JITTER_MS` | Base 2000 plus up to 100 on TCP or 1000 on TLS. |
| `NATS_RETRY_ON_FAILED_CONNECT`, `NATS_IGNORE_DISCOVERED`, `NATS_NO_RANDOMIZE`, `NATS_IGNORE_AUTH_ERROR_ABORT` | Retry initial connection, keep only explicit seeds, preserve seed order or continue on repeated auth rejection. Initial retries require a positive reconnect budget. |
| `NATS_REPLY_LIMIT`, `NATS_REPLY_BYTES`, `NATS_REPLY_IDLE_MS`, `NATS_REPLY_END_EMPTY` | Defaults to 1024 replies, 16 MiB and 100 ms idle after the first response. Set a count from 1 through 1,000,000, a positive byte budget and an idle timeout from 0 through 86,400,000 ms. Zero disables the idle timer. Optional empty terminator. |
| `NATS_JS_DOMAIN`, `NATS_JS_PREFIX` | Choose one to override the default `$JS.API` prefix. |
| `NATS_LEADER_READS` | Off by default. Set to `1` for KV key lookups and Object Store metadata reads via the [bucket's stream leader](client.md#read-a-recent-write). Follows links. Select the origin bucket to check a recent write through a mirror. |
| `NATS_JS_PUBLISH_RETRIES`, `NATS_JS_RETRY_WAIT_MS` | Two additional attempts with a 250 ms delay by default for a definite no-responders response. The maximum delay is 86,400,000 ms. |
| `NATS_RAW`, `NATS_JSON`, `NATS_SHOW_HEADERS` | Raw bytes or [JSON Lines](#machine-readable-output) on stdout and optional received headers on stderr. |

