# NATS examples

Each mode is a complete application using the public [client package](../lib). In a repository checkout, run `make examples` to build and check every mode against a temporary JetStream server. In the starter archive, follow the [build instructions](../README.md).

To run one example from the workspace root, start a disposable NATS server on `127.0.0.1:4222` first, then use

```sh
blood build --dev sample.main -o sample
./sample request
```

[The entry point](main.blood) reads `NATS_ADDR`. Use a development server with publish, subscribe and inbox permissions. The JetStream, publisher, worker and stores examples also require JetStream management permissions. They create temporary resources with unique names and remove them on normal completion. A crash or lost connection can leave resources behind.

| Mode | What to look for |
| --- | --- |
| [core](core.blood) | Own a connection in one task, publish and read back a message with a deadline. |
| [request](request.blood) | Use typed JSON and run a requester and responder on one shared connection. Drain after both tasks finish. |
| [queue](queue.blood) | Give two subscribers the same queue name. Check each job once as queued deliveries drain at shutdown. |
| [recovery](recovery.blood) | Listen for disconnect and reconnect events. Use the original subscription after a planned reconnect. |
| [metrics](metrics.blood) | Show Prometheus counters and gauges, including one deliberate command queue rejection. |
| [services](services.blood) | Share one driver and give each request a separate service binding. Swap in a recording layer for a unit test. |
| [jetstream](jetstream.blood) | Use a message ID, verify a publish receipt and confirm the consumer acknowledgment on a durable pull. |
| [publisher](publisher.blood) | Keep up to four publications in flight. Read earlier acknowledgments to make room and collect all remaining receipts before closing. |
| [worker](worker.blood) | Ask for redelivery after writing a KV entry. Verify the original result before confirming the second delivery. |
| [stores](stores.blood) | Update KV with a revision check, store a receipt in Object Store and read both back. |

## Moving from an example to a service

A queue group distributes Core messages among current subscribers. For redelivery when a worker disappears, use a durable JetStream consumer and acknowledge after your work succeeds. Handle repeated deliveries in your application.

Keep the shared driver alive for as long as its workers need it. The [request example](request.blood) puts `all` inside a named function. Passing the shared client to that function makes the lifetime of the worker tasks explicit. Both workers finish before the driver closes.

The [publisher example](publisher.blood) uses short-lived memory storage for a repeatable experiment. For persistent workloads choose appropriate storage, retention and replication. A timeout can mean that a publication succeeded but the receipt was lost. Reconcile unknown outcomes and reuse the same message ID when retrying within the stream's duplicate window.

## Recovering a connection

Run `./sample recovery` with the development server up. The example waits for a live session with `wait_connected`, asks the driver to reconnect, checks the event sequence and uses the same subscription ID afterward. Applications usually let the driver handle disconnects. When troubleshooting, check `EventListener.dropped()` for gaps in that listener, and `Stats.dropped` for messages lost to local delivery limits. Core messages published by other clients during the outage can be lost even when both counters are zero.

## Inspecting client metrics

Run `./sample metrics`. The driver rejects a message whose allocated capacity exceeds the configured byte budget, then publishes and receives one smaller message. The sample emits [Prometheus text](https://prometheus.io/docs/instrumenting/exposition_formats/) on standard output. Expect `nats_client_rejected_commands_total{reason="bytes"} 1` and `nats_client_dropped_messages_total 0`. The former counts an admission failure. The latter counts lost deliveries.

For a long-running service, collect these values from the connection that handles your workload and expose them through your existing metrics endpoint. Keep [label values bounded](https://prometheus.io/docs/practices/naming/). A subject, user or request ID can produce unbounded series and reveal application data.

## Trying a redelivery

Run `./sample worker` against a JetStream server. The first delivery creates `job.42` with the value `packed`. The worker asks the broker to [redeliver after 20 ms](https://docs.nats.io/learn/jetstream/acknowledgment). On the second delivery it checks the sequence, verifies the existing value via the stream leader and confirms its acknowledgment. The expected output is `2 deliveries, one result at revision 1`.

The write itself is the job. [KV revisions](https://docs.nats.io/learn/key-value/history-and-revisions) let the example verify that a repeated delivery did not overwrite it. Keep the key at least as long as the job can be retried. If the work updates an external database, store the job ID and its result in the same database transaction as that update. A separate KV marker cannot make the external update atomic.
