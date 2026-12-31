# Writing a NATS application in Blood

Start with `make examples`. The [sample package](../examples/package.blood) opts in to `Dep { name: "nats", allow_ffi: true }`. The [workspace](../workspace.blood) lists both packages and pins Blood 0.0.28. To use a separate workspace, copy the entire [library directory](../lib), including its package manifest and native sources, add it to your workspace members, and declare the same dependency in your application. Run `blood pkg lock` and `blood pkg fetch` to prepare a new workspace. The manifest pins AWS-LC for TLS and NKey signing.

Use [the sample entry point](../examples/main.blood) to see how to provide `nats.Network` and `std.tasks.PoolTasks`. The CLI interprets environment variables. The library takes [`Options`](../lib/core/options.blood) explicitly and defaults to `nats://127.0.0.1:4222`. Treat URLs containing credentials, private seeds, TLS keys, application headers and payloads as secrets.

## Which connection should I open?

| Application | Start here | What drives I/O |
| --- | --- | --- |
| Producer, batch job, dedicated consumer | [`with_client`](../examples/core.blood) | One task owns a linear `Client`. Its calls write, receive and process control frames. Call `poll` if you need progress between reads. |
| Web service, concurrent requests, idle subscriptions | [`with_shared`](../examples/services.blood) | One driver runs in a scoped task. Workers borrow a `SharedClient`, submit commands and wait independently. |
| Custom startup, notification or shutdown order | [Explicit driver](../integration/shared_scenarios.blood) | Create one handle, start exactly one `run`, stop it, join the task and release the handle. Register [event listeners](../integration/event_scenarios.blood) before startup to see the initial connection. |

Both [scope helpers](../lib/scoped.blood) flush buffered writes when the body succeeds with the connection still open. Errors propagate and the connection is cleaned up. Finish any child tasks inside the callback. A flush can fail *after* application work succeeded. Model retries accordingly.

### Waiting for a connection

By default a failed startup returns an error. With `Options.retry_on_failed_connect`, a shared driver can serve commands while it waits to retry its very first connection. This lets a `with_shared` callback subscribe and queue publications before a server is reachable. A direct `connect_with` keeps control until it succeeds or exhausts its policy.

- Call `bus.wait_connected(5000)` before a worker reports readiness. This waits up to five seconds for a live session, including a recovery already in progress. It leaves the retry delay alone and sends no extra traffic. A timeout or cancellation ends only that caller's wait.
- Read `bus.snapshot()` for the current status, TLS state and last error. A successful wait describes a point in time. Handle failures on later sends and receives.
- Call `bus.flush()` if you need a broker round trip. Use `bus.force_reconnect(5000)` for a planned handover. A forced reconnect during the first retry delay asks for an immediate attempt and can return before it finishes.

Use a direct owner when you can keep it servicing the socket. Sleeping for minutes or doing extensive computation between reads can prevent heartbeats, reconnects and replies. For a shared connection, keep it open for the service lifetime. Opening a connection per HTTP request adds handshakes and loses shared backpressure.

## Bind implementations in the calling scope

A Blood `service` describes operations a function needs. A `layer` implements them. A `provide` block selects the implementation for calls made in that scope. In [the complete example](../examples/services.blood), `handle_orders` provides a long-lived shared connection for two calls.

```blood
provide { nats.Messaging.Shared(bus) } {
    process(subject, "A", 42)?
    process(subject, "B", 43)?
}
```

Each `process` call binds its own request ID. `accept` only needs `Orders`.

```blood
priv fn process(subject: str, trace: str, id: u64) needs { nats.Messaging } fails { nats.Error } {
    // This binding and its trace value exist for just one request.
    provide { Orders.Live(subject, trace) } { accept(id)? }
}
```

Use a named function like `handle_orders(bus)` when installing the shared layer. With Blood 0.0.28, wiring `Messaging.Shared(bus)` directly inside the inlined `with_shared` callback can trigger `layer_captures_borrow`. The named function takes a read borrow that covers the full `provide` block.

The test provides `Orders.Recording` and runs without a broker. The [shared layer](../lib/shared/requester.blood) also supplies `Pulls`, `Inboxes`, `ConnectionInfo` and `PushEvents` for JetStream. Different bindings can coexist in different task scopes. The lifetime of the object you supply determines who shares its state.

NATS microservices are a separate wire protocol. Register subjects with `add_service` and endpoints, then dispatch requests in a [single handler](../integration/service_scenarios.blood) or [worker pool](../integration/service_pool.blood). These registrations are visible to other clients through service discovery.

## Core delivery and backpressure

- Before reading a payload from a file or socket, use `headers.max_body_size(nats.max_payload(c))?` or `options.max_body_size(bus.snapshot()?.max_payload)?` for JetStream `PublishOptions`. The returned byte count includes room for the body only. A zero result allows an empty body. An oversized header block fails. Recalculate after reconnect and handle a lower limit or a stream-specific rejection at publish time.
- `publish` accepts bytes. `Message.data` preserves binary payloads and `text()` checks UTF-8. [Headers](../lib/core/headers.blood) support repeated values. For typed data, see the [JSON example](../integration/json_scenarios.blood).
- A successful Core publish may still be buffered locally. `SharedClient.post` only admits a command to the driver. `flush` waits for the server PONG corresponding to your barrier. This does **not** confirm that a subscriber processed the message. Flush a new subscription before telling another connection that the subscriber is ready.
- If messages are already available together, pair `SharedClient.publish_batch` with `SharedClient.next_batch` to reduce task handoffs. Avoid holding back a latency-sensitive request while waiting to fill a batch. Use `make sharedbench` to [measure the tradeoff](benchmarks.md#conditions-and-interpretation).
- [`with_subscription`](../integration/subscription_scope.blood) takes a subject, optional queue group, auto-unsubscribe count and pending limits. The returned subscription ID is local to the connection. `next_for` selects it while buffering unrelated deliveries. `next_timeout` selects the next available public message. `next_for_into` and `next_into` can reuse a caller-owned `Message.empty()`. Copy anything you need before the next read. A failed read resets the destination.
- Run [`listen`](../lib/core/listen.blood) in your task for callbacks. Return `.Continue`, `.Stop` to discard pending messages or `.Drain` to finish deliveries up to the unsubscribe barrier. A [channel subscription](../lib/core/channels.blood) forwards to a caller-owned bounded channel. Do not race two readers for the same delivery.
- [Requests](../lib/core/request.blood) can overlap. Finish or cancel each handle on its originating connection. For [shared requests](../integration/request_handles.blood), use the same `SharedClient` for `wait`, `cancel` and `release_shared_request`, including requests queued before the driver connects. The deadline starts on submission. Cancelling the wait cannot undo a sent or buffered request. Use [multi-reply requests](../integration/shared_replies.blood) for fan-in with an explicit bound.
- Observe `subscription_stats`, `stats` and `next_event`. A slow subscriber can drop deliveries. Watch the dropped counter and `.SlowConsumer`. [Listeners](../lib/core/events.blood) have their own bounded queues and drop counts. Use a separate durable stream if you need an audit log.

### Request cancellation and events

Use [`RequestContext`](../lib/core/context.blood) to share one absolute monotonic deadline across several requests. Construct it once with `after_ms` or `after_ns`. An expired context returns `.DeadlineExceeded`. The timeout-based API reports `.Timeout`. A missing context is invalid. `.Scoped` has no deadline and observes cancellation of the enclosing task. Even `.Background` waits can be interrupted by task cancellation. The context version of `flush` requires a deadline.

On a direct client, a [zero-duration read](../integration/deadlines.blood) can take a queued delivery without writing to the socket. `poll(mut c, 0)` returns `false`. A zero timeout on a request or flush returns `.Timeout` and preserves earlier buffered publications. Use `send_pending` or a flush with time left to send them. A timeout after a partial write can disconnect the client. Retrying an ambiguous request could duplicate its effects.

Subscribe to events with `watch_events` before starting an explicit driver if you need connection startup notifications. Set `EventFilter.sid` and `include_current` for one subscription's current state and subsequent transitions. For a closure, call `EventListener.listen` in a worker. For a table of function pointers, construct [`EventHandlers`](../lib/core/event_handlers.blood) inside the listener task, call `set` for the event kinds of interest, then `listen` with the application state. `get` borrows the table. To change registrations between events, use `next` and `dispatch` individually. A [reconnect example](../integration/event_scenarios.blood) posts through the shared driver from the handler.

### Encoded payloads and channels

The decoded type must satisfy `std.Storable` for `listen_json`, `SharedClient.listen_json`, `receive_json_channel`, `EncodedClient.listen` and `EncodedSubscription.listen`. These operations transfer ownership of a value to the caller. Plain data such as integers, owned strings and records of owned data qualify automatically. For generic helpers, add the bound to the decoded type, for example `T: std.Json + std.Storable`. Use owned fields for the payload. A borrowed slice, a view or a function pointer cannot satisfy this bound.

For fixed schemas use the typed JSON helpers. For applications that select an encoder by name, [`EncodedClient`](../lib/codec/client.blood) borrows a shared connection. Select `default` for unwrapped strings and bytes, `json` for JSON values, or supply an explicit [Gob](../lib/codec/gob/types.blood) or [Protocol Buffers](../lib/codec/protobuf.blood) schema. Wrap application JSON records in `JsonValue`. `request_raw_with_context` encodes the request but returns the entire reply with headers. Draining or closing the encoded client affects every user of the shared connection.

[`EncoderRegistry`](../lib/codec/registry.blood) accepts local names, formats and optional functions for transforming the wire bytes by subject. Build the registry before borrowing a client from it. Registering a name affects only that registry. [These examples](../integration/encoded_scenarios.blood) cover custom formats, callbacks and raw replies.

To receive into a caller-owned channel, use [`bind_receive`](../lib/codec/channel.blood) or subscribe first and call `receive_channel` with the SID. A successful claim gives the receiver responsibility for retiring that SID. Idle expiry, cancellation and closing the channel all end the receiver. A full channel drops the value and reports `.SlowConsumer` on its SID. A malformed value reports a decoder error. Only accepted values count as deliveries. A sender exits after it consumes the closed channel's backlog. Join each worker before releasing its channel.

### Default budgets

| Resource | Default | Setting |
| --- | --- | --- |
| Connect / operation / write | 2 / 5 / 5 seconds | `Options.connect_timeout_ms`, `timeout_ms`, `write_timeout_ms` |
| Heartbeat interval / unanswered probes | 120 seconds / 2 | `ping_interval_ms`, `max_pings` |
| Read / write buffers | 64 / 32 KiB | `read_buffer`, `write_buffer` |
| Local frame payload ceiling | 64 MiB | `max_payload`. The server can advertise a smaller maximum. |
| Pending per subscription | 500,000 messages / 64 MiB | `pending_messages`, `pending_bytes` or per-SID `PendingLimits` |
| Pending memory per connection | 256 MiB | `max_pending_memory` across subscription queues and unfinished shared fetches. Zero disables this aggregate check. |
| Managed consumer acknowledgments | 65,536 messages | `subscription_ack_limit`, capped by a positive connection-wide `pending_messages` limit. An explicit consumer policy takes precedence. |
| Offline publication buffer | 8 MiB | `reconnect_buffer` |
| Shared driver admission | 1,024 commands / 64 MiB | [`SharedOptions`](../lib/shared/budget.blood) |
| Async JetStream publish | 4,000 tickets / 64 MiB retained | [`JetStream.max_pending` and `max_retry_bytes`](../lib/jetstream/api.blood) |

A periodic PING checks that the peer still responds. With the defaults, after two unanswered probes the driver declares the connection stale when the third probe is due. A PONG for a pending PING clears the missed count. Flushes and drains share the PING sequence, but sending them neither delays the next probe nor counts as a missed heartbeat. See the [half-open connection checks](../integration/heartbeat.blood). Set `ping_interval_ms` to zero to turn off periodic probes.

Each subscription has its own limits on message count and wire bytes. The connection also charges [estimated memory](../lib/core/memory.blood) for the queued message slots, subject and reply text, payload capacity, header slots and header text. This includes empty deliveries and long reply subjects. Estimate the budget from your message size and number of active subscriptions. Setting an individual limit to unlimited leaves the aggregate check in effect.

When a delivery would exceed a limit, the shared driver first looks for an already waiting Core reader. It can [hand off the message directly](../integration/shared_pressure.blood) if there is no earlier queued message for that subscription. Otherwise the client drops the incoming delivery, keeps the older messages and reports `.SlowConsumer`. Both `next_for` and `SharedClient.next_batch` can return this error before returning retained data on a later read. Watch `Stats.dropped` and its `memory_drops` subset. Inspect `Stats.pending_memory`, `Stats.peak_pending_memory` and `SubscriptionStats.pending_memory` to find the busiest queues. Deliveries handed directly to readers skip the queue.

When `SharedClient.fetch` or `SharedJetStream.fetch` waits for a complete batch, the driver [keeps its messages in the budget](../integration/memory_budget.blood) until it replies. `Stats.fetch_memory` shows this portion of `pending_memory`. A batch can contain a valid prefix and a `.SlowConsumer` error. Inspect `MessageBatch.check()` and process or redeliver the prefix according to your acknowledgment policy. A returned batch belongs to the caller. Limit its size with `FetchOptions.batch` and `max_bytes` on both drivers. For larger transfers, use `start_fetch` and process one delivery at a time.

For asynchronous JetStream publishes, `max_retry_bytes` covers retained subjects, data and headers per publisher. Header cost is the larger of the encoded block and its in-memory fields. A ticket window copies only the used fields. The multi-producer queue takes ownership and also counts reserved capacity. When both retries and message retention are disabled, a ticket window keeps only metadata. Set `max_pending` to bound ticket count independently.

Budget additional process memory for spare queue slots, delivered messages, shared commands, application channels, task stacks, socket buffers, compression, TLS and allocator caches. A queue budget cannot impose a hard limit on process memory. Use backpressure at the producer. On `.Busy`, bound retries, reduce concurrency or let the receiver catch up. Avoid spinning while holding resources the receiver needs.

By default the driver tries resolved addresses in order, staggering IPv4 and IPv6 when both are available. Set `Options.dialer` with `TcpDialer.new(timeout_ms, fallback_delay_ms)` to change the policy. A negative fallback delay tries addresses serially, zero selects 300 ms and a positive value sets the delay. A definitive refusal advances the next attempt immediately.

For a [custom dialer](../integration/dialer_scenarios.blood), implement `Dialer.routes` to return `.Some(TcpRoutes { targets })` if you want to control resolution while keeping the driver's TCP setup and stop handling. The first target selects the preferred address family. The default `.None` uses `Dialer.configured`, which calls `Dialer.connect` unless overridden. A custom dialer can return an owned connected socket, for example from `dial_tcp`. The URL still determines the TLS peer name unless overridden.

A connect timeout applies to each server attempt. It covers address resolution, the socket, TLS, WebSocket upgrade and authentication. A blocking resolver or application callback can return late. The driver cannot interrupt synchronous application code. It rechecks the budget before writing, including after receiving credentials or HTTP headers. Give external providers their own timeouts and budget separately for trying multiple servers and retry delays.

For a synchronous shared publish, `SharedOptions.timeout_ms` covers time in the command queue and any socket write triggered by accepting the message. A batch can send a prefix before timing out. If a write fails before sending a byte, the driver can roll back that message and keep earlier buffered work. A partial or ambiguous write closes the session. Neither a successful publish call nor `post` confirms delivery. Later background writes, including work admitted by `post`, use `Options.write_timeout_ms`. Use `flush` for a Core round trip or a JetStream publish receipt to confirm storage.

### Monitoring a shared connection

Use `bus.queue_stats()` to inspect [command admission](../lib/shared/budget.blood). It does not enqueue a command or perform I/O. It also works before startup, under pressure and after shutdown. Counters accumulate for the lifetime of the handle across reconnects. Each field is read independently. Other producers can use the remaining capacity after you read it.

| Observation | What to check |
| --- | --- |
| `queued_commands` approaches `capacity` or `full_rejections` increases | Producers are submitting work faster than the driver can take it. Reduce concurrency or group work that is already ready. |
| `reserved_bytes` approaches `max_queued_bytes` or `byte_rejections` increases | Check payload sizes, unused capacity and headers. A single oversized command can be refused even with an empty queue. Charges stay reserved through scheduling. |
| `driver_busy` increases | The queue admitted a command, then the driver returned `.Busy`. Check outstanding requests, pulls and conflicting subscription owners. |
| `bus.stats()?.dropped` increases | Deliveries were lost locally. Inspect per-subscription limits, application channels and `memory_drops`. The command queue tracks a different resource. |
| `bus.stats()?.lost_events` or `listener.dropped()` increases | An observer fell behind. Resample connection state before acting on the event history. |

`bus.stats()` and `bus.snapshot()` go through the driver. Record failures to sample them. A failed read does not imply zero traffic. The [metrics example](../examples/metrics.blood) shows how to report counts without including credentials, subjects or payloads.

### Failover and shutdown

See [secure connections](security.md) for verified TLS, credential rotation, discovery and logging.

`Options.servers` accepts multiple URLs. [Connection state](../lib/core/pool.blood) exposes configured and discovered servers. [Recovery](../lib/core/reconnect.blood) restores live subscriptions and remaining auto limits. The shared driver runs recovery and processes commands during backoff. The direct owner must drive I/O and can call `reconnect` after a disconnect. Configure retry policy, jitter, discovery and authentication before connecting. Run the [reconnect example](../examples/recovery.blood) to observe an intentional handover and a restored subscription. Try [verified TLS](../integration/tls_scenarios.blood), [rotating credentials](../integration/auth_scenarios.blood) and [custom dialing](../integration/dialer_scenarios.blood).

Core delivery is at most once. A disconnect can lose publications in flight. The offline buffer only helps with new publications accepted during an outage. A timeout on a state-changing operation leaves its outcome uncertain. Check [`Error.kind`](../lib/core/error.blood), `code`, `err_code` and `sid` before deciding on retry or reconciliation. A 503 `.NoResponders` differs from a timeout waiting for an existing responder.

[Offline delivery](../integration/restore.blood) waits for a PONG after restoring subscriptions. If the server cannot accept the buffered headers or payload sizes, the client keeps the queue and returns `.Unsupported` for that attempt. It also keeps the queue when it can establish that plain TCP sent no bytes. A Winsock reset can leave the count unknown even on the first call. A partial or ambiguous write discards the queue to prevent duplicate delivery. Use `buffered` to inspect local bytes and `discard_buffered_publications` to explicitly abandon the offline buffer.

`SharedClient.stop` closes the command queue and wakes a driver waiting for a TCP connection, the server greeting, TLS records, WebSocket upgrade, PONG or subscription restoration. If the driver has not started yet, `stop` releases the queued commands and wakes pending callers with `.Closed`. A writable connection can still flush admitted work. If the socket is blocked, stop interrupts the write and retires the connection. This can abandon a partial publish or queued work. A blocking resolver, application-supplied dial or external provider can still run until it returns. Use a drain for orderly delivery on an active connection.

Stop accepting new work, finish publication queues, drain subscriptions, finish callbacks and flush responses before closing. [Drain a shared client](../lib/shared/lifecycle.blood) from outside its callbacks. Consume pending manual subscriptions before the final barrier. A drain timeout does not retract an UNSUB or interrupt user code. For explicit direct ownership, install `defer nats.close(move c)` immediately after a successful connect. See the [graceful shutdown cases](../integration/graceful.blood).

## JetStream

Start with the [durable consumer example](../examples/jetstream.blood), then try [redelivery and idempotent processing](../examples/worker.blood). `JetStream {}` holds configuration. Pass `mut c` to each direct operation. For [concurrent callers](../integration/shared_jetstream.blood), use `js.shared()` inside the shared messaging layer. `JetStream.domain` and `with_prefix` select an alternate API subject. Fields ending in `_ms` use milliseconds. Wire durations in stream and consumer configurations use nanoseconds.

1. Create or bind the stream. Choose subjects, storage, replica count, retention and discard policy explicitly for production. A stream or consumer handle may cache data. Refresh it when another administrator can change the resource.
2. Publish with an acknowledgment. Check `ack.stream`, `ack.seq` and `ack.duplicate`. Set `PublishOptions.msg_id` to a stable ID for the logical operation. Deduplication is limited to the stream's duplicate window. Set a sequence expectation to reject concurrent modifications. The built-in retry policy targets definite no-responder errors. It cannot infer whether a timed-out write committed.
3. Pull from a durable consumer, process the payload, then acknowledge it. `ack` sends immediately, `ack_buffered` queues local bytes and `double_ack` waits for broker confirmation. On a shared connection, `ack_buffered_shared` uses the bounded driver queue. A rejection leaves the message retryable. Check events for later driver errors or use `double_ack_shared` when acceptance by the server matters. A crash between processing and acknowledgment can lead to redelivery. Store an idempotency key for external side effects. See [NAK, delay, progress and TERM](../lib/jetstream/message.blood).
4. For a group of successfully processed messages, `bus.post_acks(mut batch.messages)?` queues up to `MAX_SHARED_BATCH` (1,024) explicit ACKs in one command. With an explicit-ack consumer this is safe for competing workers. Each delivery gets its own ACK. Split the slice around jobs you need to retry. A validation or admission error leaves every local acknowledgment flag unchanged. Success means the driver accepted the group. A later disconnect can interrupt transmission partway through. See the [competing workers](../integration/pull_pressure.blood) and [pressure test](testing.md#checking-a-million-shared-pull-deliveries).
5. For batches use [fetch](../lib/jetstream/pull.blood), [continuous pulls](../integration/messages_scenarios.blood) or [push](../integration/shared_push.blood). Account for partial batches, idle heartbeat errors, stop counts and byte budgets. [Ordered consumers](../lib/jetstream/ordered.blood) use ephemeral state and detect gaps from consumer sequence. A filtered stream can legitimately skip stream sequence numbers. Use a durable, explicitly acknowledged consumer for recoverable work.

For throughput with one producer, use [the async window](../integration/window_scenarios.blood). Collect every result and account for errors even when waiting out of order. For multiple producers, create a [`PublishQueue`](../integration/publish_queue.blood), run one `run` or `run_with` worker, submit from scoped tasks and collect each `PubAckFuture`. `wait_ack` returns a broker receipt. `wait` also exposes the ticket, result and optional retained message. Set `retain_published` to keep original data. Releasing a future drops the caller's interest. The observer still sees the result. Drain the queue and join the worker before releasing the queue or stopping the driver.

A publish window belongs to a connection epoch. On failover, collect successful replies, recover unresolved operations and open a new window. The [cluster test](../integration/shared_cluster.blood) demonstrates retrying unresolved IDs. [Atomic publishing](../integration/atomic_scenarios.blood) and [fast batch publishing](../integration/fast_scenarios.blood) use distinct server protocols. Check the server version and stream settings first.

When a shared ordered iterator replaces a consumer after failover, the old consumer's server may still be offline. The iterator uses up to half the remaining read budget (rounded to at least one millisecond) to request deletion. It can continue reading the replacement when that request times out. Inspect the optional error returned by [`release_shared_messages`](../lib/shared/messages.blood) to detect an unconfirmed deletion.

### Recovering from an error

Match on [`Error.kind`](types.md#errorkind). Keep the [status and JetStream codes](types.md#error) when adding context. `e.with_context("creating orders stream")` preserves the cause. `e.api_error()` returns a structured value if the server supplied a JetStream error code. `e.matches(target)` compares those specific codes when present.

| Failure | What to check before continuing |
| --- | --- |
| `.Busy`, `.ReconnectBuffer` | Check [command admission](#monitoring-a-shared-connection) and the offline byte limit. Reduce in-flight work. For a batch, account for any prefix already sent. |
| `.SlowConsumer` | Inspect the subscription and connection drop counters. Drain faster or reduce the upstream rate. Core cannot replay a missed message. |
| `.Disconnected`, `.StaleConnection` | Check the retry policy, call `wait_connected` on a shared client, and reconcile in-flight operations. |
| `.Authentication`, `.Permission`, `.Tls` | Check the [credentials, trust roots and endpoint identity](security.md) or request the needed subject access. |
| `.Conflict` | Read the current state. For a KV revision conflict, reconcile the existing entry as in the [worker](../examples/worker.blood). |
| `.NotFound`, `.Deleted` | `e.is_not_found()` covers both. Inspect the specific category if a tombstone changes what you should do. |
| `.Timeout`, `.DeadlineExceeded`, `.Cancelled` | `e.is_timeout()` covers the first two. A caller that gave up waiting may still have changed broker state. |

Search any category from the checkout with `python3 tools/api.py --type ErrorKind.MissedHeartbeat`. The CLI exposes the same categories in [JSON errors](cli.md#handling-a-failed-command).

### When a receipt goes missing

A disconnect or deadline while awaiting a receipt leaves two possibilities. The command could have been lost on the way to the broker, or the broker could have accepted it and lost the response. Treat the result as unknown. If `double_ack` fails, `msg.acknowledged()` can still be false after the server recorded the ACK. See the NATS guides to [publishing](https://docs.nats.io/learn/jetstream/publishing) and [delivery and acknowledgment](https://docs.nats.io/learn/jetstream/delivery-and-acknowledgment).

| Missing reply | Recovery |
| --- | --- |
| Publish with a stable message ID | Reconnect, retry the same payload on the same stream using the original `msg_id` within the configured duplicate window. Check the returned sequence and `duplicate` flag. |
| Publish without an ID, or outside the duplicate window | Check the application record before retrying. A new publication may store a second copy. |
| Explicit consumer ACK | Resume the durable consumer. If the same job returns, check its durable effect before performing it again. See the [worker](../examples/worker.blood). |
| Request to a service | Propagate an application idempotency key if the service supports one. A fresh reply inbox does not undo the first request. |

The [loss tests](../tests/test_loss.py) drop an operation before it reaches the server, drop the confirmed receipt on the return path and hold a reply until a later request is in flight. The [Blood scenarios](../integration/loss.blood) exercise both drivers with an independent control connection.

### Choosing a subscription

- For a reusable configuration, `JetStream.with_options` resolves the prefix or domain. [`attach`](../lib/jetstream/options.blood) moves a direct connection into a context. Use `run` for operations and `into_client` to recover the connection. Live pull and push handles must be used and released on the connection that created them.
- For one request, `start_fetch` owns its delivery inbox. A [pull subscription](../integration/delivery_lifetimes.blood) reuses a wildcard inbox across sequential requests. Finish and release the active fetch before starting another. Draining retains queued data and prevents new pulls. A waiting managed fetch reports `.Timeout` on an empty batch. A no-wait fetch can return an empty batch successfully.
- `FetchOptions.deadline_ns` is an absolute time on `std.sys.Clock.now()`. On a shared connection it also bounds queueing and writing the request. `SharedOptions.timeout_ms` bounds the startup call for `start_fetch`. For a shared continuous reader, `next(timeout_ms)` also limits how long the driver can take to start a new pull. Once accepted, the pull keeps its own delivery window across short reads. A waiting batch fetch can [return an already received prefix](../integration/pull_deadlines.blood) with `.Timeout` or `.Closed` even when the driver is busy. With no deliveries the call fails directly.
- On a newly created managed pull, the first blocking `PullConsumer.fetch` may encounter a 503 before the cluster routes the consumer's NEXT subject. Within the first second, it can [retry](../lib/jetstream/pull_retry.blood) after 10, 20 and 40 ms, bounded by the caller's deadline. This applies only to a definitive no-responders response without any data. Existing consumers, raw `start_fetch`, no-wait requests, partial batches and ambiguous timeouts get no such retry.
- A continuous reader can [recover from a transient 503](../integration/pull_retry.blood) while waiting for a consumer. A short `next` timeout preserves the retry delay. Call `next` on the same reader again. A [shared reader](../lib/shared/messages.blood) releases the failed inbox and keeps a prefetched successor. Set `ConsumeOptions.max_recoveries` to zero to report the first failure.
- For continuous delivery, `ConsumeOptions.prefetch_mode` chooses a second batch or replenishment of consumed capacity. The client preserves the arrival order of interleaved [priority pulls](../integration/priority_window.blood). A shared, count-limited prioritized worker can replenish one delivery inbox across multiple requests. `outstanding_pulls` counts inboxes. Read the broker's consumer info to see its waiting request count. Priority applies while a request is outstanding. A slow worker can exhaust its allowance and let a lower-priority worker receive the next message.
- For subscription-style setup, [`SubscriptionPlan`](../lib/jetstream/subscription_plan.blood) distinguishes omitted options from explicit defaults when joining an existing durable. [Managed push](../integration/managed.blood) can acknowledge successful callbacks automatically. Unsubscribe removes consumers created by the handle and preserves borrowed ones. Before deletion the client checks the stream, consumer name, creation timestamp, delivery subject and queue group. A replacement with identical values is indistinguishable. The broker can also replace a consumer between the info and delete requests. Use a separately managed durable when ownership can change concurrently.
- For concurrent readers of a shared fetch, continuous pull, or push subscription, use [`with_receiver`](../integration/shared_receiver.blood). Size its local queue separately from the server pull window. Each reader takes one message at a time and owns its acknowledgment. A full queue pauses the worker. `next(0)` polls once, returning `.Timeout` on an empty, open queue. Read through the final `.None` or error to finish a drain. `stop` discards unread output. `wait_closed` waits for the worker and active callbacks, so manual readers can still have data to collect afterward.
- For [shared managed push](../integration/shared_managed.blood), run one `consume` worker and call `drain` or `unsubscribe` from a controlling task. When active, the worker finishes its callback and performs cleanup. Observe deletion errors on the worker and through `PushEvents`. Join it before releasing the handle.

## KV, objects and backups

- [The bucket example](../examples/stores.blood) uses `create`, revision-checked `update` and `get`. Treat `.Conflict` as a signal to refresh and reconsider the write. Deletes and purges create markers. Set history high enough for your recovery window. [Snapshots](../lib/kv/snapshot.blood) can only return retained revisions.
- For [Object Store](../integration/object_scenarios.blood), use `put_bytes` and `get_bytes` only when buffering the entire object is acceptable. `put_from` and `get_to` transfer chunks. Treat bytes written to a sink as provisional until the final digest passes. [`get_file`](../lib/object/files.blood) publishes a replacement file only after verification, sync and close. A completed download can replace an existing path.
- [Renaming an object](../lib/object/metadata.blood) with `update_meta` publishes metadata under the new name, then purges the old revision. A reader or watcher can see both names in between. If the source revision has disappeared, the client tries to remove its own destination revision and returns `.Conflict` on successful cleanup. A newer destination survives. Serialize changes to both names when possible. After a timeout or failed cleanup, inspect both names and verify contents before retrying.
- Normal reads reject deleted objects. Use `info_including_deleted` to inspect a marker by name. Use `open_reader_including_deleted` to follow links, read a live target normally or inspect the deleted target with immediate EOF. Check `reader.info.deleted` to distinguish a deletion from a live empty object. Release the reader in all cases.
- [Snapshot and restore](../integration/backup.blood) transfer stream archives, separate from KV snapshots. Test restoration before relying on an archive. Do not assume every server accepts newer configuration fields.

### Read a recent write

A replica can answer a direct read before it has caught up. When checking a write, open the **origin bucket** and call `leader_reads()` on its handle. For example, use `kv.leader_reads().get(mut c, key)?` or `store.leader_reads().get_string(mut c, name)?`. On a shared handle, omit `mut c`. The method returns a new handle. Other callers keep their original read policy.

Key lookups and object metadata queries on this handle use `STREAM.MSG.GET`. Object downloads use an ordered consumer for chunks, including small objects. The preference [follows object links](../integration/object_leader.blood) to the target bucket, including when inspecting a deletion marker. Watches and listings keep their usual behavior. KV snapshots require direct access and return `.Unsupported` on a leader-only handle.

A mirror has its own stream leader and may still lag the origin. A writer can also replace the value between requests. Use revision checks when updating it.

## Resource ownership

Prefer the scoped helpers. When an operation returns a linear handle, use `defer` at acquisition and consume it once with `move`. Finish protocol work such as drain, acknowledgment or digest verification explicitly. Resource cleanup alone does not establish delivery. Use the [API reference](api.md) or `python3 tools/api.py release` for exact signatures. Shared releases sometimes need an active layer and may return an optional cleanup error. Release the child before its driver or effect scope ends.

Examples include [requests](../integration/request_handles.blood), [event listeners](../integration/event_scenarios.blood), [ordered pull](../integration/ordered_fetch.blood), [ordered push](../integration/ordered_push.blood), [watches](../integration/shared_kv.blood), [object readers and writers](../integration/shared_object.blood) and [service pools](../integration/service_pool.blood).

See [coverage](parity.md), [testing](testing.md) and [performance](benchmarks.md) before choosing defaults for a deployment.
