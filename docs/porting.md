# Porting a Go application to Blood

Use this as a search index for [nats.go v1.56.0](https://pkg.go.dev/github.com/nats-io/nats.go@v1.56.0), [jetstream](https://pkg.go.dev/github.com/nats-io/nats.go@v1.56.0/jetstream) and [micro](https://pkg.go.dev/github.com/nats-io/nats.go@v1.56.0/micro). Search for the Go name, then look up a Blood entry point in [the API reference](api.md) or run `python3 tools/api.py name`. Rows describe a way to port an operation, including differences and missing features. **A listed name does not imply equivalent behavior.** See [coverage and test evidence](parity.md).

Run a lookup to print migration notes, current signatures and source locations. Matching is case-insensitive and accepts a method name alone or a qualified name.

```sh
python3 tools/api.py --go Conn.RequestWithContext
python3 tools/api.py --go jetstream.Consumer.Fetch
python3 tools/api.py --go GetObjectShowDeleted
```

Start by choosing [a connection owner](client.md#which-connection-should-i-open). For a Go service sharing a connection across goroutines, the usual starting point is [`with_shared`](../examples/services.blood). For a single loop that owns the socket, start with [`with_client`](../examples/core.blood). This index generally shows the direct API. Look for [`SharedClient`](api.md#sharedclient), [`SharedJetStream`](api.md#sharedjetstream), shared handles and `_shared` variants for task-safe use. A method on a linear handle may also need a mutable connection. Release it on the original connection before closing that connection.

[Connections](#connections) · [Security and transport](#security-and-transport) · [Core messaging](#core-messaging) · [Lifecycle](#lifecycle) · [JetStream](#jetstream) · [Publishing](#publishing) · [Consumers](#consumers) · [Key Value](#key-value) · [Object Store](#object-store) · [Microservices](#microservices) · [Inventory scope](#inventory-scope)

## Connections

[Options and defaults](../lib/core/options.blood) use milliseconds for durations. Rescale `time.Duration` values and check for sub-millisecond truncation. Use the signed adapters for limits received from application configuration. The remaining unsigned fields require explicit conversion of Go sentinels.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| nats | GetDefaultOptions Connect | `Options` `Options.apply` `ConnectOption` `connect_url` `connect_with` | Use `Options {}` for defaults. `apply` validates a list of optional changes together. Set `primary` to keep a preferred first peer when shuffling backups. |
| nats.Options | Connect | `connect_with` `with_client` `with_shared` | The two scope helpers own startup, successful-exit flush and cleanup. |
| nats | Name NoEcho PermissionErrOnSubscribe | `Options` | Set `name`, `no_echo` and `permission_err_on_subscribe`. |
| nats | Timeout WriteBufferSize SyncQueueLen | `Options` `TcpDialer.new` `PendingLimits.from_signed` | Set `connect_timeout_ms` and `write_buffer`. Set pending message and byte budgets separately. |
| nats | PingInterval MaxPingsOutstanding | `Options` `poll` | Set `ping_interval_ms` and signed `max_pings`. A negative limit marks the connection stale at the first scheduled ping. A direct client advances during calls. |
| nats | NoReconnect MaxReconnects DontRandomize | `Options` | See `max_reconnect` and `randomize`. Use zero for no automatic reconnect. There is no negative unlimited setting. |
| nats | ReconnectWait ReconnectJitter ReconnectBufSize | `Options` | Configure `reconnect_wait_ms`, both jitter fields and `reconnect_buffer`. The byte cap is strict by default. Opt into Go’s last-frame overshoot with `allow_final_reconnect_frame`. |
| nats | RetryOnFailedConnect IgnoreAuthErrorAbort IgnoreDiscoveredServers | `Options` `SharedClient.run` `SharedClient.wait_connected` | Use `retry_on_failed_connect`, `ignore_auth_error_abort` and `ignore_discovered`. A retrying shared driver can hold subscriptions and buffer offline sends during initial retries. |
| nats | CustomReconnectDelay ReconnectToServer | `ReconnectPolicy` `ReconnectChoice` | A layer chooses an eligible index and a delay on each attempt. |
| nats | UseOldRequestStyle CustomInboxPrefix | `Options` | See `legacy_requests` and `inbox_prefix`. |
| nats | DrainTimeout | `drain` `SharedClient.drain` `SharedClient.drain_and_close` | Supply a timeout when draining. Use `drain_and_close` for a hard connection cutoff. |
| nats | FlusherTimeout ReconnectOnFlusherError | `Options` `flush_timeout` | Set `write_timeout_ms` and `reconnect_on_flusher_error`. A confirmed zero-byte plaintext timeout can preserve a pending record. Ambiguous writes are never replayed. |
| nats | SkipSubjectValidation | `Options` | Set `skip_subject_validation` for publishing. The client still checks length and control bytes. |

## Security and transport

[Signing](../lib/security/credentials.blood), [TLS](../lib/security/tls.blood) and [WebSocket](../lib/websocket/upgrade.blood) hooks are services. Provide replacements for the lifetime of the connection so they are available on reconnect. The CLI's [environment variables](cli.md) are interpreted by the CLI.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| nats | UserInfo Token | `Options` | Choose `user` and `password`, or `token`. |
| nats | UserInfoHandler TokenHandler | `Identity` `Login` | Select `.Login(name)` and provide a layer. |
| nats | UserCredentials NkeyOptionFromSeed | `Identity` `Signer.Files` | Choose `.Credentials(path)`, `.Files` for split files or `.SeedFile(path)`. |
| nats | UserCredentialBytes UserJWTAndSeed | `Signer.Credentials` `Signer.Split` | Bind the material in memory and use `.Memory`. |
| nats | UserJWT Nkey | `Signer` `sign_credentials` `sign_user_seed` | Use an external signer layer for application-controlled nonce signing. |
| nats | Secure ClientTLSConfig RootCAs ClientCert TLSHandshakeFirst | `TlsOptions` `TlsCredentials` | Verified TLS, trust roots, mTLS and TLS-first. Arbitrary Go TLS configuration and insecure verification bypass are unavailable. |
| nats | Compression ProxyPath WebSocketConnectionHeaders WebSocketConnectionHeadersHandler | `WebSocketOptions` `WebSocketHeaders` | Supply a proxy path, static headers or a per-upgrade provider. Compression requires no context takeover. |
| nats | Dialer SetCustomDialer SkipHostLookup | `TcpDialer.new` `tcp_dialer` `Dialer` `TcpRoutes` `dial_tcp` | Set `Options.dialer` to control timeouts and dual-stack fallback. Supply a dialer layer with `routes` to override resolution, or use a literal address. |
| nats.CustomDialer | Dial | `Dialed` | Return an owned connected TCP descriptor and remote address within the monotonic deadline. |
| nats | MultipathTCP | `Options` `requested_multipath` `multipath_tcp` `Dialer.Multipath` | On Linux set `multipath` to opt in or out per connection. Check negotiated support separately. |
| nats | InProcessServer | `Provider` `TransportProvider` `Options` | Select `.InProcess(name)` on `Options.provider`. The application supplies a connected stream and server. The URL still selects the TLS identity. |
| nats.InProcessConnProvider | InProcessConn | `TransportProvider` `DialRequest.attach` `DialRequest.secure` `Dialed` | A layer returns a transport for the supplied descriptor. Use `secure` for a verified TLS-first connection. Require that handshake with `require_provider_tls`. |

## Core messaging

[Messages](../lib/core/protocol.blood) own their bytes. [Subscription IDs](../lib/core/subscribe.blood) belong to one connection. A callback loop runs in your task. For parallel callbacks, start scoped tasks with a shared connection and wait for them during shutdown.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| nats | NewMsg DecodeHeadersMsg | `Message.new` `decode_headers` | Supply a subject and bytes. Decode the wire header block separately. |
| nats.Header | Add Set Get Values Del | `Headers.add` `Headers.set` `Headers.get` `Headers.values` `Headers.remove` | Preserve repeated values and handle validation failures. |
| nats.Msg | Size Equal | `Message.size` `Message.equal` | Equality ignores local subscription and ACK state. |
| nats.Msg | Respond RespondMsg | `respond` `respond_msg` | Pass the connection explicitly. |
| nats.Conn | Publish PublishMsg PublishRequest | `publish` `publish_msg` `publish_request` | Core publish can buffer. Flush at a server ordering boundary. |
| nats | NewInbox | `new_inbox` | Pass the desired prefix. |
| nats.Conn | NewInbox NewRespInbox | `inbox` | Creates a unique subject using the configured prefix. Request routing is managed internally. |
| nats.Conn | Request RequestMsg | `request` `request_msg` `request_async` | For an asynchronous handle, finish or cancel it on the originating connection. |
| nats.Conn | RequestWithContext RequestMsgWithContext | `SharedClient.request_with_context` `ConnectionRef.request_msg_with_context` `RequestContext` `SharedRequest.cancel` | Use an absolute deadline or the current task scope. Cancelling the wait cannot undo a sent request. |
| nats.Conn | SubscribeSync QueueSubscribeSync | `subscribe` `queue_subscribe` `with_subscription` | Use the returned SID for reads or a scope for automatic cleanup. |
| nats.Conn | Subscribe QueueSubscribe | `subscribe_with` `listen` `SharedClient.listen` | Register first, then run the callback loop. Select `.Continue`, `.Stop` or `.Drain`. |
| nats.Conn | ChanSubscribe ChanQueueSubscribe QueueSubscribeSyncWithChan | `channel_subscribe` `channel_queue_subscribe` `ConnectionRef.channel_subscribe` | Read from the caller-owned channel. Channel depth and capacity belong to the receiver. |
| nats.Conn | NumSubscriptions | `num_subscriptions` | Inspect the count on the current connection. |
| nats.Subscription | Type IsValid IsDraining | `subscription_info` `is_subscribed` `subscription_status` | Inspect `kind` and `status` by SID. |
| nats.Subscription | NextMsg NextMsgWithContext Msgs MsgsTimeout | `next_for` `next_for_into` `SharedClient.next_with_context` `RequestContext` | Use bounded reads or a shared context. The direct `next_for_into` reuses the destination. |
| nats.Subscription | QueuedMsgs Pending MaxPending PendingLimits Delivered Dropped | `subscription_stats` `pending_stats` `SharedClient.pending_stats` | Inspect `queued`, `bytes`, high water marks, limits, deliveries and drops by SID. The pending API rejects channel subscriptions. |
| nats.Subscription | ClearMaxPending SetPendingLimits | `clear_max_pending` `set_pending_limits` `PendingLimits.from_signed` | Adjust counters or limits for one SID. The signed adapter rejects zero and maps negative values to unlimited. |
| nats.Subscription | Unsubscribe AutoUnsubscribe Drain | `unsubscribe` `auto_unsubscribe` `drain_subscription` | Use `subscribe_with` to install an initial auto limit in the SUB write. |
| nats.Subscription | StatusChanged SetClosedHandler | `watch_events` `EventFilter` `EventListener.listen` | Filter by SID and set `include_current` to observe the initial status. Subscription closure ends this listener. |
| nats | NewEncodedConn RegisterEncoder EncoderForType | `EncodedClient.new` `EncoderRegistry.new` `EncoderRegistry.register` `EncoderRegistry.lookup` `EncoderRegistry.client` | Borrow a shared connection. Register custom names and override built-ins in an application-owned registry before creating clients. |
| nats.Encoder | Encode Decode | `Encoder.encode` `Encoder.decode` `Encoding` `WireValue` `JsonValue` `GobRecord` `ProtoMessage` | Choose `default`, `json`, `gob` or `protobuf`. Use explicit Gob declarations or protobuf fields for application schemas. An encoder can transform the encoded bytes by subject. |
| nats.EncodedConn | Publish PublishRequest Request RequestWithContext | `EncodedClient.publish` `EncodedClient.publish_request` `EncodedClient.request` `EncodedClient.request_with_context` `EncodedClient.request_raw` `EncodedClient.request_raw_with_context` | Use `Binding.single` for a typed value. Raw replies keep their headers and bypass the decoder. A missing context fails before encoding. |
| nats.EncodedConn | Subscribe QueueSubscribe BindSendChan BindRecvChan BindRecvQueueChan | `EncodedClient.subscribe` `EncodedClient.queue_subscribe` `EncodedClient.listen` `EncodedClient.subscribe_callback` `EncodedClient.bind_send` `EncodedClient.bind_receive` `EncodedClient.receive_channel` | Run the listener or channel pump in the calling task or a scoped worker. Supply a queue in `SubscriptionOptions` or attach to an existing SID with `receive_channel`. |
| nats.EncodedConn | Flush FlushTimeout Close Drain LastError | `EncodedClient.flush` `EncodedClient.flush_timeout` `EncodedClient.close` `EncodedClient.drain` `EncodedClient.last_error` | Closing or draining also affects other users of the same shared connection. The shared driver owns the error state. |

## Lifecycle

Events go through [bounded listeners](../lib/core/events.blood). Register before starting an explicit shared driver to observe the initial connection. Handle expiration and dropped events. Re-read the [connection snapshot](../lib/core/pool.blood) if an observer falls behind.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| nats.Conn | Flush FlushTimeout FlushWithContext RTT Buffered | `flush` `flush_timeout` `SharedClient.flush_with_context` `rtt_ns` `buffered` | Flush waits for PONG. Use a relative timeout or a request context with a deadline. RTT is in nanoseconds. |
| nats.Conn | Barrier | `SharedClient.barrier` | Waits for earlier callback deliveries on the shared driver. Avoid waiting inside a callback the barrier depends on. |
| nats.Conn | Close Drain | `close` `drain` `start_drain` `finish_drain` | Close consumes the direct client. Use two phases to keep replies possible while callbacks finish. |
| nats.Conn | Status IsConnected IsClosed IsReconnecting IsDraining | `status` `Status` `SharedClient.status` | Inspect connection state. A callback is not required. |
| nats.Conn | Stats LastError MaxPayload | `stats` `last_error` `max_payload` | Check negotiated and local limits before sizing batches. |
| nats.Conn | ConnectedUrl ConnectedUrlRedacted ConnectedAddr LocalAddr | `connected_url` `connected_url_with_userinfo` `connected_addr` `local_addr` | The default URL is redacted. The explicit userinfo variant can expose secrets. Keep it out of logs. |
| nats.Conn | TLSConnectionState | `tls_state` | Negotiated protocol, cipher, server name and peer digest. A Go connection state object is unavailable. |
| nats.Conn | ConnectedServerId ConnectedServerName ConnectedDomain ConnectedServerVersion ConnectedClusterName ConnectedServerJetStream | `server_info` `ServerInfo` | Read `id`, `name`, `domain`, `version`, `cluster` and `jetstream`. |
| nats.Conn | GetClientIP GetClientID HeadersSupported AuthRequired TLSRequired IsSystemAccount RemoteAccount | `server_info` `client_id` | See `client_ip`, `client_id`, `headers`, `auth_required`, `tls_required`, `system_account` and `account`. The client ID accessor reports `.Unsupported` when omitted. |
| nats.Conn | Servers DiscoveredServers ServerPool SetServerPool ForceReconnect | `servers` `discovered_servers` `server_pool` `set_server_pool` `force_reconnect` | Pool changes and active socket changes are separate operations. |
| nats.Conn | StatusChanged RemoveStatusListener | `watch_events` `EventListener.stop` `release_listener` | Stop delivery and release the listener. |
| nats | ConnectHandler DisconnectHandler DisconnectErrHandler ReconnectHandler ReconnectErrHandler | `EventListener.listen` `Event.error` | Observe transitions and failures. A startup failure can return directly to the caller. |
| nats | DiscoveredServersHandler ErrorHandler ClosedHandler LameDuckModeHandler | `SharedClient.listen_events` `next_event` | Receive events in a scoped task or poll from a direct connection. |
| nats | NoCallbacksAfterClientClose | `Options` `EventListener.stop` | Set `no_callbacks_after_client_close` to suppress close notifications on explicit shutdown. Join callbacks that already started. |
| nats.Conn | SetDisconnectHandler SetDisconnectErrHandler SetReconnectHandler SetClosedHandler SetErrorHandler SetDiscoveredServersHandler | `SharedClient.watch_events` `EventFilter` `EventHandlers.set` `EventHandlers.listen` | Register function pointers by event kind on a listener task. A `None` entry removes a registration. Use `listen_events` directly for closures with captures or effects. |
| nats.Conn | DisconnectErrHandler ReconnectHandler DiscoveredServersHandler ClosedHandler ErrorHandler | `EventHandlers.get` `EventHandlers.dispatch` | Read the callback in the owning task. Each listener controls its own registrations. Use `.Disconnected`, `.Reconnected`, `.Discovered`, `.Closed`, `.ServerError` and `.SlowConsumer` as needed. |

## JetStream

The [context](../lib/jetstream/api.blood) holds settings. The direct API takes the connection as a separate argument. Use `JetStream.shared` to run through the scoped messaging service. Wire configuration fields such as stream `max_age` and consumer `ack_wait` use **nanoseconds**. Client timeouts marked `_ms` use **milliseconds**.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| nats.Conn | JetStream | `JetStream.legacy` `JetStream.managed_pull` `JetStream.managed_push` `SharedJetStream.managed_push` | Legacy defaults retain publications and disable automatic publish retries. Managed handles track which consumers they created. |
| jetstream | New NewWithAPIPrefix NewWithDomain | `JetStream.with_options` `JetStream.with_prefix` `JetStream.domain` `JetStreamOptions` | Choose one domain or API prefix. Omitting both selects `$JS.API`. |
| jetstream | WithDefaultTimeout WithClientTrace | `JetStreamOptions` `TraceOptions` `ClientTrace` | Set `timeout_ms` and select trace events. Install the layer in the calling scope. Trace data can contain application secrets. |
| jetstream.JetStream | AccountInfo Conn Options | `JetStream.account_info` `JetStream.options` `JetStream.attach` `JetStreamClient.connection` `JetStreamClient.run` | Read an independent option snapshot. Attach a direct connection to keep both in one linear handle. |
| jetstream.JetStreamError | APIError | `Error.api_error` `ApiFailure` | Inspect the original API code, error code and description when present. |
| jetstream.APIError | Error APIError Is | `Error.matches` `Error.with_context` `Error.message` `Error.legacy_message` | Compare structured errors or inspect contextual failures. Choose a modern or legacy diagnostic at the boundary. |
| jetstream.StreamManager | CreateStream UpdateStream CreateOrUpdateStream | `JetStream.create_stream` `JetStream.update_stream` `JetStream.create_or_update_stream` | Return stream information. Obtain a handle when cached access is useful. |
| jetstream.StreamManager | Stream StreamNameBySubject DeleteStream | `JetStream.stream` `JetStream.stream_name_by_subject` `JetStream.delete_stream` | Fetch by name, resolve ownership by subject or delete. |
| jetstream.StreamManager | ListStreams StreamNames | `JetStream.iter_streams` `JetStream.iter_stream_names` | Lazy pages. Use `list_streams` or `stream_names` on the context for eager collection. |
| jetstream.StreamInfoLister | Info Err | `Listing.next` | A page failure propagates at the read. |
| jetstream.StreamNameLister | Name Err | `Listing.next` | Inspect `missing` for incomplete server results. |
| jetstream | WithStreamListSubject | `JetStream.iter_streams` `JetStream.iter_stream_names` | Supply a filter string. |
| jetstream.Stream | Info CachedInfo | `Stream.info` `Stream.cached_info` `Stream.share` `SharedStream.info` | Refresh the cached summary with `info`. The cache excludes the per-subject map. Share the handle for concurrent refreshes. |
| jetstream | WithDeletedDetails WithSubjectFilter | `StreamInfoOptions` `Stream.refresh_details` | See `deleted_details` and `subjects_filter`. |
| jetstream.Stream | Purge | `Stream.purge` | Check stream retention and purge settings first. |
| jetstream | WithPurgeSubject WithPurgeSequence WithPurgeKeep | `PurgeOptions` | See `filter`, `seq` and `keep`. Choose one of a sequence cutoff and a keep count. |
| jetstream.Stream | GetMsg GetLastMsgForSubject | `Stream.get_msg` `Stream.get_last_msg` `JetStream.direct_get` | Use the explicit direct API when needed. A replica can lag the leader. |
| jetstream | WithGetMsgSubject | `GetOptions` `Stream.get_message` | Select `next_by_subj` for the next matching message at or after a sequence. |
| jetstream.Stream | DeleteMsg SecureDeleteMsg | `Stream.delete_msg` `Stream.secure_delete_msg` | Request the corresponding broker operation. Storage guarantees depend on server and medium. |

## Publishing

An asynchronous publication has two steps. First submit it within the pending and byte budgets. Then collect its individual acknowledgment or error before releasing the pipeline. Choose [an owned window](../integration/window_scenarios.blood) or [a multi-producer queue](../integration/publish_queue.blood). A timeout leaves the commit outcome unknown.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| jetstream.Publisher | Publish PublishMsg | `JetStream.publish` `JetStream.publish_msg` `JetStream.publish_with` `JetStream.publish_msg_with` `PublishParameters` | Wait for an ACK. Use the checked message form for a context or `ack_wait_ns` and server preconditions. |
| jetstream.Publisher | PublishAsync PublishMsgAsync | `JetStream.publisher` `AsyncPublisher.publish` `AsyncPublisher.publish_msg_with` `JetStream.publish_queue` `SharedClient.publish_queue` | Use tickets in one task or a running queue for several producers. A connection-bound queue observes disconnects even when idle. |
| jetstream.Publisher | PublishAsyncPending PublishAsyncComplete CleanupPublisher | `AsyncPublisher.pending` `AsyncPublisher.complete_with` `release_publisher` | Completion requires driving the window. Drain results before release. |
| jetstream.PubAckFuture | Ok Err Msg | `PubAckFuture.wait` `PublishResult.ack` `PublishResult.message` | Wait for a result, then inspect the ACK or error. Enable `retain_published` for access to the original message. |
| jetstream | WithPublishAsyncErrHandler WithPublishAsyncAckHandler | `AsyncPublisher.complete_with` `PublishQueue.run_with` | Supply a per-result callback. |
| jetstream | WithPublishAsyncMaxPending WithPublishAsyncTimeout WithStallWait | `JetStreamOptions` `AsyncPublisher.publish_wait` `PublishQueue.publish_wait` | Configure `max_pending`, `ack_timeout_ms` and a per-submission stall wait. The retained byte budget can bind before the count limit. |
| jetstream | WithMsgID WithMsgTTL WithExpectStream WithExpectLastSequence WithExpectLastMsgID | `PublishOptions` | See `msg_id`, `ttl`, `expected_stream`, `expected_last_seq` and `expected_last_msg_id`. |
| jetstream | WithExpectLastSequencePerSubject WithExpectLastSequenceForSubject | `PublishOptions` | Use `expected_last_subject_seq` and optionally `expected_subject` for a different subject. |
| jetstream | WithRetryAttempts WithRetryWait | `PublishOptions` | See `retry_attempts` and `retry_wait_ms`. Only definite no-responder failures are retryable this way. |
| jetstream | WithScheduleAt WithScheduleEvery WithScheduleCron | `Schedule.at` `Schedule.every` `Schedule.cron` | Pass the resulting schedule in publish options. |
| jetstream | WithScheduleTarget WithScheduleSource WithScheduleTTL WithScheduleTTLNever WithScheduleTimeZone WithScheduleRollup | `Schedule` | See `target`, `source`, `ttl` (including `"never"`), `time_zone` and `rollup`. The stream must allow scheduling. |

## Consumers

[Pull example](../examples/jetstream.blood) · [Push](../integration/shared_push.blood) · [Ordered recovery](../integration/ordered_fetch.blood) · [Priority groups](../integration/priority_scenarios.blood)

A `Consumer` is a stream/name pair. A `PullConsumer` or `PushConsumer` holds cached information. A `Fetch` or `Messages` cursor owns live delivery state. Keep these responsibilities separate when replacing Go's consumer and subscription objects.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| jetstream.StreamConsumerManager jetstream.ConsumerManager | CreateConsumer UpdateConsumer CreateOrUpdateConsumer | `JetStream.create_consumer` `JetStream.update_consumer` `JetStream.create_or_update_consumer` | Obtain consumer information. Use `bind_pull` on the context for a handle. The stream methods take the stream name from the handle. |
| jetstream.StreamConsumerManager jetstream.ConsumerManager | Consumer OrderedConsumer | `JetStream.pull_consumer` `JetStream.ordered_consumer` `Stream.consumer` `Stream.ordered_consumer` | Choose regular pull or an ordered cursor that manages ephemeral recreation. |
| jetstream.StreamConsumerManager jetstream.ConsumerManager | CreatePushConsumer UpdatePushConsumer CreateOrUpdatePushConsumer PushConsumer | `JetStream.create_push_consumer` `JetStream.update_push_consumer` `JetStream.create_or_update_push_consumer` `JetStream.push_consumer` | Configure a delivery subject. The stream handle exposes matching methods. |
| jetstream.StreamConsumerManager jetstream.ConsumerManager | DeleteConsumer PauseConsumer ResumeConsumer | `JetStream.delete_consumer` `JetStream.pause_consumer` `JetStream.resume_consumer` | Available through the stream handle as well. |
| jetstream.StreamConsumerManager jetstream.ConsumerManager | ResetConsumer ResetConsumerToSequence | `JetStream.reset_consumer` `Stream.reset_consumer` | Use zero for the server default, or specify a stream sequence. Inspect `reset_seq` in the response. |
| jetstream.ConsumerManager | ListConsumers ConsumerNames UnpinConsumer | `JetStream.iter_consumers` `JetStream.iter_consumer_names` `Stream.unpin_consumer` | For eager pages use `Stream.list_consumers` and `Stream.consumer_names`. |
| jetstream.ConsumerInfoLister | Info Err | `Listing.next` | Results and failures are returned by reads. |
| jetstream.ConsumerNameLister | Name Err | `Listing.next` | Read until exhausted. |
| jetstream.Consumer | Fetch FetchBytes FetchNoWait | `PullConsumer.fetch` `PullConsumer.fetch_bytes` `PullConsumer.fetch_no_wait` `PullConsumer.fetch_with` `JetStream.start_fetch` | Use a collected batch or start a streaming read. A one-shot fetch never automatically reissues an ambiguous pull. |
| jetstream.Consumer | Consume Messages Next | `PullConsumer.consume` `PullConsumer.messages` `PullConsumer.messages_shared` `PullConsumer.next_msg` | Use a callback, iterator or single fetch. The shared driver also serves other connection users while a pull is outstanding. |
| jetstream.Consumer | Info CachedInfo | `PullConsumer.refresh` `PullConsumer.cached_info` `PullConsumer.share` `SharedPullConsumer.info` | Refresh before using mutable server state. A shared handle coordinates concurrent cache snapshots. |
| jetstream.PushConsumer | Consume Info CachedInfo | `PushConsumer.consume` `PushConsumer.refresh` `PushConsumer.cached_info` `JetStream.channel_push` `SharedJetStream.with_ordered_push` | Use a channel for buffered delivery. A scoped ordered receiver can monitor heartbeats independently of application reads. |
| jetstream | FetchMinPending FetchMinAckPending FetchPrioritized FetchPriorityGroup | `FetchOptions` | See `min_pending`, `min_ack_pending`, `priority`, `group` and `pin_id`. |
| jetstream | FetchMaxBytes FetchMaxWait FetchHeartbeat FetchContext NextMaxWait NextContext | `FetchOptions.checked` `FetchParameters` `NextOptions` `Messages.next_with` `SharedMessages.next_with` | Supply a context or a relative timeout. Fetch waits take nanoseconds and next-message waits take milliseconds. Negative limits are rejected before conversion. |
| jetstream | PullMaxMessagesWithBytesLimit WithMessagesErrOnMissingHeartbeat | `ConsumeOptions` `PrefetchMode` | Set `fetch.batch`, `fetch.max_bytes` and `error_on_missing_heartbeat`. Choose a second batch or a window that only restores consumed capacity. |
| jetstream.MessageBatch | Messages Error | `MessageBatch` `MessageBatch.check` `Fetch.next` `SharedFetch.receiver` `MessageReceiver.failure` | Handle partial results. Check the terminal error even when a batch or receiver has delivered messages. |
| jetstream.MessagesContext | Next Stop Drain | `Messages.next` `Messages.stop` `Messages.drain` `release_messages` | Drain and keep reading if pending deliveries matter. Remember to release. |
| jetstream.ConsumeContext | Stop Drain Closed | `Flow` `Messages.is_closed` `MessageReceiver.stop` `MessageReceiver.drain` `MessageReceiver.wait_closed` | Request a transition from inside the callback or stop a shared receiver from a separate task. Join the task before releasing its resources. |
| nats.Subscription | ConsumerInfo InitialConsumerPending Fetch FetchBatch | `JetStream.subscription_consumer_info` `PushSubscription.initial_consumer_pending` `PullConsumer.subscribe` `PullSubscription.fetch` `PullSubscription.fetch_batch` | A pull subscription has a reusable wildcard inbox. Release the current fetch before starting another. Initial pending is a creation-time snapshot. |
| jetstream.Msg | Data Headers Subject Reply | `Message` | Use the corresponding lowercase fields. |
| jetstream.Msg nats.Msg | Metadata Ack Nak NakWithDelay InProgress Term | `Message.metadata` `Message.metadata_view` `Message.ack` `Message.ack_buffered` `Message.ack_buffered_shared` `Message.nak` `Message.ack_with` `Message.ack_shared_with` `AckAction` | Borrow metadata while the message is live. Buffered ACKs complete on local admission. Use a double ACK for server confirmation. `NakAfterNs` takes a nanosecond delay. |
| jetstream.Msg | DoubleAck TermWithReason | `Message.double_ack` `Message.term_with_reason` | Double ACK waits for server confirmation. |
| nats.Msg | AckSync | `Message.double_ack` `AckParameters` `Message.ack_with` | Use a confirmed action or specify a context or `wait_ns` for a bounded server confirmation. |

## Key Value

Use [revision-aware writes](../lib/kv/entry.blood) for optimistic concurrency. A default direct read can hit a replica. Select `KeyValue.leader_reads` on the origin bucket when you need to check a recent write.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| jetstream.KeyValueManager | KeyValue CreateKeyValue UpdateKeyValue CreateOrUpdateKeyValue DeleteKeyValue | `JetStream.key_value` `JetStream.create_key_value` `JetStream.update_key_value` `JetStream.create_or_update_key_value` `JetStream.delete_key_value` | Bucket administration takes a name or configuration. |
| jetstream.KeyValueManager | KeyValueStoreNames KeyValueStores | `JetStream.iter_key_value_names` `JetStream.iter_key_value_stores` | Iterate lazily or collect. |
| jetstream.KeyValueNamesLister | Name Error | `BucketNames.next` | Inspect each call for errors. |
| jetstream.KeyValueLister | Status Error | `Stores.next` | Inspect each call for errors. |
| jetstream.KeyValue | Get GetRevision History | `KeyValue.get` `KeyValue.get_revision` `KeyValue.history` | To inspect a tombstone use `KeyValue.entry`. |
| jetstream.KeyValue | Put PutString Create Update | `KeyValue.put` `KeyValue.create` `KeyValue.update` | Send text as UTF-8 bytes. Update requires the expected revision. |
| jetstream.KeyValue | Delete Purge PurgeDeletes | `KeyValue.delete` `KeyValue.purge` `KeyValue.purge_deletes` | Delete writes a marker. Purge rolls up prior versions. Purge-deletes takes an age cutoff in milliseconds. |
| jetstream | LastRevision PurgeTTL KeyTTL | `DeleteOptions` `KeyValue.delete_with` `KeyValue.create_with_ttl` | Configure a revision expectation and marker TTL or per-key expiration. Verify bucket TTL support. |
| jetstream.KeyValue | Watch WatchAll WatchFiltered | `KeyValue.watch` `KeyValue.watch_all` `KeyValue.watch_filtered` | Read the initial view through `.Ready`, then continue for live events. With `updates_only` there is no initial view or boundary. |
| jetstream | IncludeHistory UpdatesOnly IgnoreDeletes MetaOnly ResumeFromRevision | `WatchOptions` `WatchOptions.with_history` `WatchOptions.with_updates_only` | Use the corresponding fields or checked builders. History and updates-only are mutually exclusive. |
| jetstream.KeyWatcher | Updates Stop | `KeyWatcher.next` `KeyWatcher.stop_checked` `SharedKeyWatcher.forward_to` `release_watcher` | Read the iterator or forward events to a bounded channel. Check for terminal and cleanup errors. |
| jetstream.KeyValue | Keys ListKeys ListKeysFiltered | `KeyValue.keys` `KeyValue.list_keys` `KeyValue.list_keys_filtered` | Use a lister for large key sets. The eager call reports `.NotFound` for an empty bucket. |
| jetstream.KeyLister | Keys Stop | `KeyLister.next` `KeyLister.stop` `SharedKeyLister.forward_to` `release_key_lister` | Iterate one key at a time or send results to a channel from the shared driver. |
| jetstream.KeyValue | Bucket Status | `KeyValue` `KeyValue.status` | Read the `bucket` field or obtain server status. |
| jetstream.KeyValueStatus jetstream.KeyValueBucketStatus | Bucket Values History TTL Bytes LimitMarkerTTL Metadata IsCompressed Config BackingStore | `KeyValueStatus` `KeyValueStatus.config` `KeyValueStatus.is_compressed` | Counts and TTL are fields. Read metadata and marker TTL from the configuration. The backing store is JetStream. |
| jetstream.KeyValueBucketStatus | StreamInfo | `KeyValueStatus` | Read `info`. |
| jetstream.KeyValueEntry | Bucket Key Value Revision Created Delta Operation | `KeyValueEntry` | Read fields directly. Use `text` for validated UTF-8. |

## Object Store

[Transfers](../lib/object/transfer.blood) can be streamed or buffered. Treat partially downloaded data as provisional until length, chunk count and SHA-256 have been verified. For bounded memory use a reader or a file. Put operations can report a revision conflict when two writers update the same name.

Use [`ObjectStore.leader_reads` or `SharedObjectStore.leader_reads`](client.md#read-a-recent-write) to check recent writes on the origin. The preference applies to linked targets as well.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| jetstream.ObjectStoreManager | ObjectStore CreateObjectStore UpdateObjectStore CreateOrUpdateObjectStore DeleteObjectStore | `JetStream.object_store` `JetStream.create_object_store` `JetStream.update_object_store` `JetStream.create_or_update_object_store` `JetStream.delete_object_store` | Bucket administration and binding. |
| jetstream.ObjectStoreManager | ObjectStoreNames ObjectStores | `JetStream.iter_object_store_names` `JetStream.iter_object_stores` | List names or bucket status lazily. |
| jetstream.ObjectStoreNamesLister | Name Error | `BucketNames.next` | A page failure propagates during iteration. |
| jetstream.ObjectStoresLister | Status Error | `Stores.next` | Errors are returned by reads. |
| jetstream.ObjectStore | Put PutBytes PutString PutFile | `ObjectStore.put_from` `ObjectStore.put` `ObjectStore.put_bytes` `ObjectStore.put_file` | Use UTF-8 bytes for text. File upload takes explicit object metadata and a local path. |
| jetstream.ObjectStore | Get GetBytes GetString GetFile | `ObjectStore.open_reader` `ObjectStore.get_bytes` `ObjectStore.get_string` `ObjectStore.get_file` | Set a size budget with `get_bytes_limited`. File download replaces the destination after verification, sync and close. |
| jetstream.ObjectResult | Info Error | `ObjectReader` `ObjectReader.failure` `release_reader` | Inspect `info` and `verified`, propagate read errors and release the reader. |
| jetstream.ObjectStore | GetInfo UpdateMeta Delete | `ObjectStore.info` `ObjectStore.update_meta` `ObjectStore.delete` | Update metadata to rename an object. |
| jetstream.ObjectStore | AddLink AddBucketLink Seal | `ObjectStore.add_link` `ObjectStore.add_bucket_link` `ObjectStore.seal` | Take care with sealing. Treat it as irreversible. |
| jetstream.ObjectStore | Watch List Status | `ObjectStore.watch` `ObjectStore.list` `ObjectStore.status` | Object watches need metadata bodies, so `meta_only` is invalid. |
| jetstream.ObjectWatcher | Updates Stop | `ObjectWatcher.next` `ObjectWatcher.stop` `release_object_watcher` | Observe the initial scan boundary and stop explicitly. |
| jetstream.ObjectStoreStatus jetstream.ObjectBucketStatus | Bucket Description TTL Storage Replicas Sealed Size BackingStore Metadata IsCompressed | `ObjectStoreStatus` `ObjectStoreStatus.config` `ObjectStoreStatus.is_compressed` | Read `bucket`, `sealed` and `size` directly, and the other settings from the configuration. The backing store is JetStream. |
| jetstream.ObjectBucketStatus | StreamInfo | `ObjectStoreStatus` | Read `info`. |
| jetstream | GetObjectInfoShowDeleted ListObjectsShowDeleted | `ObjectStore.info_including_deleted` `ObjectStore.list` | Pass the show-deleted flag when listing. |
| jetstream | GetObjectShowDeleted | `ObjectStore.open_reader_including_deleted` `SharedObjectStore.open_reader_including_deleted` | Follow object links and return the target's deletion record with immediate EOF. This does not retrieve old data. |
| jetstream | GetObjectDigestValue DecodeObjectDigest | `object_digest` `decode_object_digest` | Finalize a SHA-256 state to produce the Object Store digest or decode an existing digest. |

## Microservices

[Register endpoints](../integration/service_scenarios.blood) on a service and run its dispatch loop. To handle requests concurrently, see the [worker pool](../integration/service_pool.blood). The application supplies the Blood handler layer and owns its tasks.

| Go owner | Names | Blood entry points | Porting notes |
| --- | --- | --- | --- |
| micro | AddService ControlSubject | `add_service` `control_subject` `ServiceConfig` `ServiceVerb.from_code` | Set an initial endpoint on the service config if desired. Control responders implement PING, INFO and STATS. |
| micro.Service | AddEndpoint AddGroup | `MicroService.add_endpoint` `ServiceGroup` `ServicePool.add_endpoint` | Groups construct endpoint configurations. Register the endpoint on the service or a running pool. |
| micro.Group | AddGroup AddEndpoint | `ServiceGroup.group` `ServiceGroup.endpoint` | Nested groups inherit a queue setting and add a subject prefix. |
| micro | WithEndpointSubject WithEndpointMetadata WithEndpointMetadataKey WithEndpointPendingLimits | `EndpointConfig` | Set `subject`, `metadata` and `limits` before adding the endpoint. |
| micro | WithEndpointQueueGroup WithEndpointQueueGroupDisabled WithGroupQueueGroup WithGroupQueueGroupDisabled | `EndpointConfig.with_queue_group` `ServiceGroup` | Use `.None` for inheritance and `.Some("")` to disable queueing. Check the group's defaults before overriding. |
| micro.Service | Info Stats Reset Stop Stopped | `MicroService.info` `MicroService.stats` `MicroService.reset` `MicroService.stop` `MicroService.stopped` `ServicePool.observe` `ServiceObserver.run` | Use the pool lifecycle after transferring ownership. Run a scoped observer for connection and endpoint events. |
| micro | ContextHandler | `EndpointHandler` `ServiceHooks` | Supply request-specific capabilities inside the handler. There is no Go context adapter. |
| micro.Handler micro.HandlerFunc | Handle | `EndpointHandler` `MicroService.serve_one` `ServicePool.serve` | One handler layer can route by endpoint. |
| micro.Request | Respond RespondJSON Error | `ServiceReply.new` `ServiceReply.json` `ServiceReply.json_checked` `ServiceReply.error` `MicroService.respond` | Return a reply from a handler or answer a linear request. The checked JSON adapter rejects channels and functions. |
| micro | WithHeaders | `ServiceReply` | Supply `headers` on the reply. |
| micro.Request | Data Headers Subject Reply | `ServiceRequest` | Inspect the owned `message`. |
| micro.Headers | Get Values | `Headers.get` `Headers.values` | Read the first value or all values. |
| micro.NATSError | Error Unwrap Is | `Message.service_error` `ServiceFailure.from_error` `ServiceFailure.message` `ServiceFailure.matches` `ServiceFailure.caused_by` | Keep the subject and original error for matching, and distinguish transport failures from error replies. |

## Inventory scope

`make port-check` runs [a Go syntax tree check](../bench/portcheck/main.go) using the module selected by [go.mod](../bench/go.mod). It inventories exported top-level functions, explicitly declared methods on exported types, and named exported methods in public interfaces. It counts embedded interfaces at their declaration. It checks the code names in the Blood column against [the compiler output](api.md). This detects added, removed, duplicated and misspelled names. Test the behavior separately.

Excluded are test hooks and test files, string formatting and JSON marshaling methods, constants, fields, option types used as conversions, and the deprecated root-package JetStream interfaces and helpers. Extensions of `Conn`, `Subscription` and `Msg` in those older files are included to help migrate existing call sites. For data models, see [stream configuration](../lib/jetstream/stream_config.blood), [consumer configuration](../lib/jetstream/consumer_config.blood) and [Go model comparisons](../tests/test_json.py).
