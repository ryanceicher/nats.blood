# Public types and defaults

Use the [signature index](api.md) for functions and layers. Each declaration below links to its implementation. Structures list public fields and show defaults where declared. Fields without a default are required in a literal. Services and traits list the methods available to their callers.

[Structures](#structures) · [Enums](#enums) · [Services](#services) · [Traits](#traits) · [Capability bundles](#capability-bundles) · [Constants](#constants)

## Structures

[AccountInfo](#accountinfo) · [AccountLimits](#accountlimits) · [AckParameters](#ackparameters) · [ApiFailure](#apifailure) · [ApiStats](#apistats) · [AsyncPublisher](#asyncpublisher) · [AtomicBatch](#atomicbatch) · [BackoffOptions](#backoffoptions) · [Binding](#binding) · [BucketNames](#bucketnames) · [Client](#client) · [ClusterInfo](#clusterinfo) · [CommandQueueStats](#commandqueuestats) · [ConnectionRef](#connectionref) · [ConnectionState](#connectionstate) · [ConsumeOptions](#consumeoptions) · [Consumer](#consumer) · [ConsumerConfig](#consumerconfig) · [ConsumerInfo](#consumerinfo) · [ConsumerPage](#consumerpage) · [ConsumerPause](#consumerpause) · [DeleteOptions](#deleteoptions) · [DeliveryInbox](#deliveryinbox) · [DesiredClusterInfo](#desiredclusterinfo) · [DesiredClusterOrigin](#desiredclusterorigin) · [DesiredPeerInfo](#desiredpeerinfo) · [Diagnostic](#diagnostic) · [DialRequest](#dialrequest) · [Dialed](#dialed) · [DirectBatch](#directbatch) · [DirectOptions](#directoptions) · [DirectPage](#directpage) · [EncodedClient](#encodedclient) · [EncodedSubscription](#encodedsubscription) · [Encoder](#encoder) · [EncoderRegistry](#encoderregistry) · [EndpointConfig](#endpointconfig) · [EndpointInfo](#endpointinfo) · [EndpointStats](#endpointstats) · [Error](#error) · [Event](#event) · [EventFilter](#eventfilter) · [EventHandlers](#eventhandlers) · [EventListener](#eventlistener) · [ExternalStream](#externalstream) · [FastBatch](#fastbatch) · [FastOptions](#fastoptions) · [FastResult](#fastresult) · [FastStatus](#faststatus) · [Fetch](#fetch) · [FetchOptions](#fetchoptions) · [FetchParameters](#fetchparameters) · [GetOptions](#getoptions) · [GobField](#gobfield) · [GobMember](#gobmember) · [GobPair](#gobpair) · [GobRecord](#gobrecord) · [GobType](#gobtype) · [Header](#header) · [Headers](#headers) · [JetStream](#jetstream) · [JetStreamClient](#jetstreamclient) · [JetStreamOptions](#jetstreamoptions) · [JsonValue](#jsonvalue) · [KeyLister](#keylister) · [KeySnapshot](#keysnapshot) · [KeySnapshotOptions](#keysnapshotoptions) · [KeyValue](#keyvalue) · [KeyValueConfig](#keyvalueconfig) · [KeyValueEntry](#keyvalueentry) · [KeyValueStatus](#keyvaluestatus) · [KeyWatcher](#keywatcher) · [Listing](#listing) · [LostStreamData](#loststreamdata) · [Message](#message) · [MessageBatch](#messagebatch) · [MessageChannel](#messagechannel) · [MessageReceiver](#messagereceiver) · [Messages](#messages) · [MicroService](#microservice) · [MigrationStatus](#migrationstatus) · [MsgMetadata](#msgmetadata) · [MsgMetadataView](#msgmetadataview) · [NextOptions](#nextoptions) · [NotCallable](#notcallable) · [ObjectInfo](#objectinfo) · [ObjectLink](#objectlink) · [ObjectMeta](#objectmeta) · [ObjectMetaOptions](#objectmetaoptions) · [ObjectReader](#objectreader) · [ObjectStore](#objectstore) · [ObjectStoreConfig](#objectstoreconfig) · [ObjectStoreStatus](#objectstorestatus) · [ObjectWatcher](#objectwatcher) · [ObjectWriter](#objectwriter) · [Options](#options) · [OrderedConfig](#orderedconfig) · [OrderedConsumer](#orderedconsumer) · [OrderedPush](#orderedpush) · [OrderedPushOptions](#orderedpushoptions) · [OrderedReceiver](#orderedreceiver) · [OrderedRequest](#orderedrequest) · [PeerInfo](#peerinfo) · [PendingLimits](#pendinglimits) · [Placement](#placement) · [PriorityGroupState](#prioritygroupstate) · [ProtoField](#protofield) · [ProtoMessage](#protomessage) · [ProvidedTransport](#providedtransport) · [PubAck](#puback) · [PubAckFuture](#pubackfuture) · [PublishOptions](#publishoptions) · [PublishParameters](#publishparameters) · [PublishQueue](#publishqueue) · [PublishResult](#publishresult) · [PullConsumer](#pullconsumer) · [PullSubscription](#pullsubscription) · [PurgeOptions](#purgeoptions) · [PushConsumer](#pushconsumer) · [PushOptions](#pushoptions) · [PushSubscription](#pushsubscription) · [RePublish](#republish) · [ReconnectChoice](#reconnectchoice) · [Replies](#replies) · [ReplyOptions](#replyoptions) · [Request](#request) · [Schedule](#schedule) · [SequenceInfo](#sequenceinfo) · [Server](#server) · [ServerInfo](#serverinfo) · [ServiceConfig](#serviceconfig) · [ServiceError](#serviceerror) · [ServiceFailure](#servicefailure) · [ServiceGroup](#servicegroup) · [ServiceIdentity](#serviceidentity) · [ServiceInfo](#serviceinfo) · [ServiceNotifications](#servicenotifications) · [ServiceObserver](#serviceobserver) · [ServicePing](#serviceping) · [ServicePool](#servicepool) · [ServiceReply](#servicereply) · [ServiceRequest](#servicerequest) · [ServiceStats](#servicestats) · [SharedAsyncPublisher](#sharedasyncpublisher) · [SharedAtomicBatch](#sharedatomicbatch) · [SharedClient](#sharedclient) · [SharedFastBatch](#sharedfastbatch) · [SharedFetch](#sharedfetch) · [SharedJetStream](#sharedjetstream) · [SharedKeyLister](#sharedkeylister) · [SharedKeyValue](#sharedkeyvalue) · [SharedKeyWatcher](#sharedkeywatcher) · [SharedManagedPush](#sharedmanagedpush) · [SharedMessages](#sharedmessages) · [SharedObjectReader](#sharedobjectreader) · [SharedObjectStore](#sharedobjectstore) · [SharedObjectWatcher](#sharedobjectwatcher) · [SharedObjectWriter](#sharedobjectwriter) · [SharedOptions](#sharedoptions) · [SharedOrderedConsumer](#sharedorderedconsumer) · [SharedOrderedPush](#sharedorderedpush) · [SharedPullConsumer](#sharedpullconsumer) · [SharedPushSubscription](#sharedpushsubscription) · [SharedReplies](#sharedreplies) · [SharedRequest](#sharedrequest) · [SharedStream](#sharedstream) · [SnapshotOptions](#snapshotoptions) · [Stats](#stats) · [StoredMessage](#storedmessage) · [Stores](#stores) · [Stream](#stream) · [StreamAlternate](#streamalternate) · [StreamConfig](#streamconfig) · [StreamConsumerLimits](#streamconsumerlimits) · [StreamConsumerSource](#streamconsumersource) · [StreamInfo](#streaminfo) · [StreamInfoOptions](#streaminfooptions) · [StreamPage](#streampage) · [StreamSnapshot](#streamsnapshot) · [StreamSource](#streamsource) · [StreamSourceInfo](#streamsourceinfo) · [StreamState](#streamstate) · [SubjectTransform](#subjecttransform) · [SubscriptionInfo](#subscriptioninfo) · [SubscriptionOptions](#subscriptionoptions) · [SubscriptionPlan](#subscriptionplan) · [SubscriptionRef](#subscriptionref) · [SubscriptionStats](#subscriptionstats) · [TcpDialer](#tcpdialer) · [TcpRoutes](#tcproutes) · [Tier](#tier) · [TlsMaterial](#tlsmaterial) · [TlsOptions](#tlsoptions) · [TlsState](#tlsstate) · [TraceOptions](#traceoptions) · [UserProof](#userproof) · [WatchOptions](#watchoptions) · [WebSocketOptions](#websocketoptions)

### AccountInfo

[`pub struct AccountInfo`](../lib/jetstream/api.blood#L205)

- `usage: Tier`
- `api: ApiStats`
- `domain: str = ""`
- `tiers: std.Map<str, Tier> = Map.new()`

### AccountLimits

[`pub struct AccountLimits`](../lib/jetstream/api.blood#L182)

- `max_memory: i64 = 0`
- `max_storage: i64 = 0`
- `max_streams: i64 = 0`
- `max_consumers: i64 = 0`
- `max_ack_pending: i64 = 0`
- `memory_max_stream_bytes: i64 = 0`
- `storage_max_stream_bytes: i64 = 0`
- `max_bytes_required: bool = false`

### AckParameters

[`pub struct AckParameters`](../lib/jetstream/ack_options.blood#L7)

Supplying either a context or a wait requests server confirmation. Use confirmed to wait with the default timeout. Progress can be sent repeatedly. The other actions are final once they succeed.

- `context: std.Option<RequestContext> = .None`
- `wait_ns: std.Option<i64> = .None`
- `confirmed: bool = false`

### ApiFailure

[`pub struct ApiFailure`](../lib/jetstream/api.blood#L85) · [Methods](api.md#apifailure)

The concrete API error envelope returned by JetStream.

- `code: u64`
- `err_code: u64 = 0`
- `description: str = "JetStream API error"`

### ApiStats

[`pub struct ApiStats`](../lib/jetstream/api.blood#L174)

- `level: u64 = 0`
- `total: u64 = 0`
- `errors: u64 = 0`
- `inflight: u64 = 0`

### AsyncPublisher

[`pub linear struct AsyncPublisher`](../lib/jetstream/async_publish.blood#L5) · [Methods](api.md#asyncpublisher)

One wildcard inbox services all the publications in this pipeline. Tickets are local to this publisher. Always release it on the original connection.

All fields are private.

### AtomicBatch

[`pub linear struct AtomicBatch`](../lib/jetstream/atomic.blood#L5) · [Methods](api.md#atomicbatch)

Atomic publish (ADR-50). The server holds uncommitted messages for a limited time. Release without a commit never sends a commit marker.

All fields are private.

### BackoffOptions

[`pub struct BackoffOptions`](../lib/jetstream/backoff.blood#L6)

Retry schedule for idempotent operations. Supply a positive attempt count (std.u64.MAX for an open-ended loop) or an explicit list of delays. A custom list delays the first attempt as well.

- `attempts: u64 = 0`
- `initial_ms: u64 = 1000`
- `factor: u64 = 2`
- `max_ms: u64 = 60000`
- `skip_initial: bool = false`
- `intervals_ms: std.Vec<u64> = []`

### Binding

[`pub struct Binding<T: std.Portable>`](../lib/codec/binding.blood#L6) · [Methods](api.md#binding)

Applications can wire a subject to one value, a stream of values or a handler. Channel references borrow the caller's storage for the duration of use.

All fields are private.

### BucketNames

[`pub struct BucketNames`](../lib/jetstream/stores.blood#L4) · [Methods](api.md#bucketnames)

Bucket names use STREAM.NAMES so a name lookup never loads stream configs.

All fields are private.

### Client

[`pub linear struct Client`](../lib/client.blood#L66)

One owner drives the protocol. Queues are bounded, and a message returned by next/next_for owns its data independently of the receive buffer.

All fields are private.

### ClusterInfo

[`pub struct ClusterInfo`](../lib/jetstream/stream_config.blood#L182)

- `name: str = ""`
- `raft_group: str = ""`
- `leader: str = ""`
- `leader_since: std.Option<str> = .None`
- `system_account: bool = false`
- `traffic_account: str = ""`
- `replicas: std.Vec<PeerInfo> = []`
- `desired: std.Option<DesiredClusterInfo> = .None`

### CommandQueueStats

[`pub struct CommandQueueStats`](../lib/shared/budget.blood#L22)

Gauges and cumulative counters for one shared command queue. A command can reserve bytes before admission and during execution. These values exclude incoming deliveries and JetStream publish windows.

- `queued_commands: u64`
- `capacity: u64`
- `reserved_bytes: u64`
- `max_queued_bytes: u64`
- `full_rejections: u64` — Refused because the command queue had no free slots.
- `byte_rejections: u64` — Refused because the command could not reserve its byte charge.
- `driver_busy: u64` — Admitted, but the driver returned Busy while scheduling the work.

### ConnectionRef

[`pub struct ConnectionRef`](../lib/shared/reference.blood#L7) · [Methods](api.md#connectionref)

A borrowed connection slot for optional services. Missing connections, missing messages and stopped drivers have distinct errors. Sending an absent message takes precedence over checking the connection.

- `client: std.Option<view SharedClient> = .None`

### ConnectionState

[`pub struct ConnectionState`](../lib/shared/lifecycle.blood#L6)

A consistent view of the connection at one point in the driver's loop. buffered counts protocol bytes, including offline records. queued_bytes() reports memory reserved by producers still waiting on the driver.

- `status: Status`
- `url: str`
- `address: str`
- `local_address: str = ""`
- `max_payload: u64`
- `buffered: u64`
- `buffer_capacity: u64 = 0`
- `subscriptions: u64`
- `subscription_ack_limit: u64 = 65536` — Effective default MaxAckPending on managed subscriptions.
- `waiting_calls: u64 = 0`
- `waiting_pulls: u64 = 0`
- `last_error: std.Option<Error>`
- `tls: std.Option<TlsState>`
- `multipath: std.Option<bool> = .None`

### ConsumeOptions

[`pub struct ConsumeOptions`](../lib/jetstream/messages.blood#L8)

- `fetch: FetchOptions = FetchOptions { batch: 128, wait_ms: 30000 }`
- `prefetch: u64 = 0` — Start a second pull as the remaining count reaches the threshold. Zero keeps one outstanding pull unless prefetch_bytes is set.
- `prefetch_bytes: u64 = 0` — Also prefetch when at most this many bytes remain in a byte-limited pull.
- `prefetch_mode: PrefetchMode = .Batch`
- `stop_after: u64 = 0`
- `max_recoveries: u64 = 16` — Maximum consecutive recoveries per Next, also bounded by its deadline. Zero disables automatic recovery.
- `error_on_missing_heartbeat: bool = false`
- `report_disconnects: bool = false` — Return the server shutdown advisory before awaiting recovery. A subsequent next or consume resumes the same iterator.

### Consumer

[`pub struct Consumer`](../lib/jetstream/consumer_config.blood#L103)

A consumer reference can be saved and reused without an Info round trip.

- `stream: str`
- `name: str`

### ConsumerConfig

[`pub struct ConsumerConfig`](../lib/jetstream/consumer_config.blood#L23)

Leave both name and durable_name empty for an ephemeral consumer. Setting deliver_subject selects push delivery. Time fields are integer nanoseconds except for RFC3339 opt_start_time and pause_until.

- `name: str = ""`
- `durable_name: str = ""`
- `description: str = ""`
- `deliver_policy: DeliverPolicy = .All`
- `opt_start_seq: u64 = 0`
- `opt_start_time: std.Option<str> = .None`
- `ack_policy: AckPolicy = .Explicit`
- `ack_wait: u64 = 0`
- `max_deliver: i64 = 0`
- `backoff: std.Vec<u64> = []`
- `filter_subject: str = ""`
- `replay_policy: ReplayPolicy = .Instant`
- `rate_limit_bps: u64 = 0`
- `sample_freq: str = ""`
- `max_waiting: i64 = 0`
- `max_ack_pending: i64 = 0`
- `headers_only: bool = false`
- `max_batch: i64 = 0`
- `max_expires: u64 = 0`
- `max_bytes: i64 = 0`
- `inactive_threshold: u64 = 0`
- `num_replicas: u64 = 0`
- `mem_storage: bool = false`
- `filter_subjects: std.Vec<str> = []`
- `metadata: std.Map<str, str> = Map.new()`
- `pause_until: std.Option<str> = .None`
- `priority_policy: std.Option<PriorityPolicy> = .None`
- `priority_timeout: u64 = 0`
- `priority_groups: std.Vec<str> = []`
- `deliver_subject: str = ""`
- `deliver_group: str = ""`
- `flow_control: bool = false`
- `idle_heartbeat: u64 = 0`

### ConsumerInfo

[`pub struct ConsumerInfo`](../lib/jetstream/consumer_config.blood#L74) · [Methods](api.md#consumerinfo)

- `stream_name: str`
- `name: str`
- `created: str`
- `config: ConsumerConfig`
- `delivered: SequenceInfo = SequenceInfo {}`
- `ack_floor: SequenceInfo = SequenceInfo {}`
- `num_ack_pending: u64 = 0`
- `num_redelivered: u64 = 0`
- `num_waiting: u64 = 0`
- `num_pending: u64 = 0`
- `cluster: std.Option<ClusterInfo> = .None`
- `push_bound: bool = false`
- `ts: str = ""`
- `priority_groups: std.Vec<PriorityGroupState> = []`
- `paused: bool = false`
- `pause_remaining: i64 = 0`
- `reset_seq: u64 = 0`

### ConsumerPage

[`pub struct ConsumerPage`](../lib/jetstream/consumer.blood#L147)

- `total: u64`
- `offset: u64`
- `limit: u64`
- `consumers: std.Vec<ConsumerInfo> = []`
- `missing: std.Vec<str> = []`

### ConsumerPause

[`pub struct ConsumerPause`](../lib/jetstream/consumer_config.blood#L95)

- `paused: bool = false`
- `pause_until: str = ""`
- `pause_remaining: i64 = 0`

### DeleteOptions

[`pub struct DeleteOptions`](../lib/kv/entry.blood#L146)

- `revision: std.Option<u64> = .None`
- `purge: bool = false`
- `ttl: str = ""`

### DeliveryInbox

[`pub struct DeliveryInbox`](../lib/shared/inboxes.blood#L6) · [Methods](api.md#deliveryinbox)

A driver-owned subscription for service protocols. The connection ID prevents using a SID on a different connection by mistake.

All fields are private.

### DesiredClusterInfo

[`pub struct DesiredClusterInfo`](../lib/jetstream/stream_config.blood#L173)

- `created: str`
- `name: str = ""`
- `replicas: std.Vec<DesiredPeerInfo> = []`
- `origin: std.Option<DesiredClusterOrigin> = .None`
- `status: std.Option<MigrationStatus> = .None`

### DesiredClusterOrigin

[`pub struct DesiredClusterOrigin`](../lib/jetstream/stream_config.blood#L159)

- `replicas: u64`
- `placement: std.Option<Placement> = .None`
- `retention: std.Option<RetentionPolicy> = .None`

### DesiredPeerInfo

[`pub struct DesiredPeerInfo`](../lib/jetstream/stream_config.blood#L152)

- `name: str`
- `offline: bool = false`
- `peer: str = ""`

### Diagnostic

[`pub struct Diagnostic`](../lib/jetstream/diagnostic.blood#L31) · [Methods](api.md#diagnostic)

Add diagnostic context without overwriting the cause or its code.

- `context: str`
- `cause: Error`

### DialRequest

[`pub struct DialRequest`](../lib/core/provider.blood#L11) · [Methods](api.md#dialrequest)

Credential-free parameters for a configured transport. The private TLS configuration is used only by secure(), with the original server name.

Other fields are private.

- `provider: Provider`
- `host: str`
- `port: u16`
- `deadline_ns: u64`

### Dialed

[`pub linear struct Dialed`](../lib/core/dialer.blood#L5)

A connected TCP descriptor with exclusive ownership. The client switches it to nonblocking mode, registers it with the poller, and closes it.

- `fd: std.os.Fd`
- `remote: std.sys.SocketAddr`
- `multipath: std.Option<bool> = .None`
- `in_process: bool = false`

### DirectBatch

[`pub struct DirectBatch`](../lib/jetstream/direct.blood#L28)

- `messages: std.Vec<StoredMessage>`
- `page: DirectPage`

### DirectOptions

[`pub struct DirectOptions`](../lib/jetstream/direct.blood#L7)

A page of messages in stream sequence order, or the most recent value for each subject matching multi_last. The server may stop at max_bytes after a complete message. JetStream.max_direct_bytes is a hard limit.

- `batch: u64 = 256`
- `seq: u64 = 0`
- `next_by_subj: str = ""`
- `start_time: std.Option<str> = .None`
- `max_bytes: u64 = 0`
- `multi_last: std.Vec<str> = []`
- `up_to_seq: u64 = 0`
- `up_to_time: std.Option<str> = .None`

### DirectPage

[`pub struct DirectPage`](../lib/jetstream/direct.blood#L18)

- `count: u64 = 0`
- `bytes: u64 = 0`
- `pending: u64 = 0`
- `last_seq: u64 = 0`
- `up_to_seq: u64 = 0`
- `next: std.Option<DirectOptions> = .None` — Continuation preserving the multi-subject snapshot, when provided.

### EncodedClient

[`pub struct EncodedClient`](../lib/codec/client.blood#L6) · [Methods](api.md#encodedclient)

A borrowed connection and an encoder selected at runtime. All I/O and lifecycle state belong to the same shared driver as the unencoded API.

All fields are private.

### EncodedSubscription

[`pub struct EncodedSubscription<T: std.Portable>`](../lib/codec/callback.blood#L25) · [Methods](api.md#encodedsubscription)

All fields are private.

### Encoder

[`pub struct Encoder`](../lib/codec/registry.blood#L7) · [Methods](api.md#encoder)

A format plus optional subject-aware wire transformations. Append the result to the empty output buffer and return None, or return an error. Use WireValue for application types other than the built-in types.

- `format: Encoding = .Default`
- `wrap: std.Option<fn(str, [u8], mut std.bytes.Bytes) -> std.Option<Error>> = .None`
- `unwrap: std.Option<fn(str, [u8], mut std.bytes.Bytes) -> std.Option<Error>> = .None`

### EncoderRegistry

[`pub struct EncoderRegistry`](../lib/codec/registry.blood#L15) · [Methods](api.md#encoderregistry)

Register codecs during assembly, before borrowing the registry for a client. Each registry can override the built-in names independently.

All fields are private.

### EndpointConfig

[`pub struct EndpointConfig`](../lib/service/types.blood#L26) · [Methods](api.md#endpointconfig)

- `name: str`
- `subject: str = ""`
- `queue_group: std.Option<str> = .None` — None inherits the service group, Some("") disables queueing.
- `metadata: std.Map<str, str> = Map.new()`
- `limits: std.Option<PendingLimits> = .None`

### EndpointInfo

[`pub struct EndpointInfo`](../lib/service/types.blood#L81)

- `name: str`
- `subject: str`
- `queue_group: str`
- `metadata: std.Option<std.Map<str, str>> = .None`

### EndpointStats

[`pub struct EndpointStats`](../lib/service/types.blood#L97)

- `name: str`
- `subject: str`
- `queue_group: str`
- `num_requests: u64 = 0`
- `num_errors: u64 = 0`
- `last_error: str = ""`
- `processing_time: u64 = 0`
- `average_processing_time: u64 = 0`
- `data: str = "null"`

### Error

[`pub struct Error`](../lib/core/error.blood#L73) · [Methods](api.md#error)

A server status or JetStream error retains both the HTTP-style code and the more specific JetStream err_code. Locally detected errors use zero.

- `reason: str` — Diagnostic text. It may contain data supplied by a peer. Avoid parsing or logging it verbatim.
- `kind: ErrorKind = .Protocol` — Stable local category for programmatic handling.
- `code: u64 = 0` — Protocol or service status when present. Zero if unavailable.
- `err_code: u64 = 0` — Specific JetStream API error code when present. Zero otherwise.
- `sid: u64 = 0` — The owning subscription when known. Zero means connection-wide.

### Event

[`pub struct Event`](../lib/client.blood#L13) · [Methods](api.md#event)

Other fields are private.

- `kind: EventKind`
- `detail: str = ""`
- `sid: u64 = 0`

### EventFilter

[`pub struct EventFilter`](../lib/core/events.blood#L5)

Empty kinds selects all future events. A nonzero sid restricts delivery to that subscription and ends the listener when the subscription closes.

- `kinds: std.Vec<EventKind> = []`
- `sid: u64 = 0`
- `capacity: u64 = 64`
- `include_current: bool = false` — For a scoped listener, enqueue the subscription's current status before future transitions. Retired SIDs get a closed queue.

### EventHandlers

[`pub struct EventHandlers<State>`](../lib/core/event_handlers.blood#L12) · [Methods](api.md#eventhandlers)

A listener task owns its callback registrations. The caller supplies application state at dispatch time. A plain EventListener.listen closure can handle events directly when it needs effects or captures.

All fields are private.

### EventListener

[`pub struct EventListener`](../lib/core/events.blood#L42) · [Methods](api.md#eventlistener)

An independent bounded queue. A slow listener drops new events without blocking the driver or another observer. Always release_listener.

All fields are private.

### ExternalStream

[`pub struct ExternalStream`](../lib/jetstream/stream_config.blood#L43)

- `api: str`
- `deliver: str = ""`

### FastBatch

[`pub linear struct FastBatch`](../lib/jetstream/fast.blood#L5) · [Methods](api.md#fastbatch)

A single fast-ingest batch bound to one connection generation. Release this handle even after an error. Release cannot roll back data.

All fields are private.

### FastOptions

[`pub struct FastOptions`](../lib/jetstream/fast_control.blood#L7)

Fast ingest is not atomic. A successful prefix can be visible even on timeout or failure. The server can reduce the flow below max_flow at any time. Each window is one flow interval, not one data message.

- `max_flow: u64 = 256`
- `outstanding: u64 = 2`
- `allow_gaps: bool = false` — Allow reports of gaps and rejected writes without ending the batch. The final count then covers sequence positions, not stored messages.
- `ping_ms: u64 = 250` — Retry a missing flow acknowledgment by pinging, never by republishing. Zero disables automatic pings. Waiting is bounded by JetStream.timeout_ms.

### FastResult

[`pub struct FastResult`](../lib/jetstream/fast_control.blood#L32)

- `ack: PubAck`
- `status: FastStatus`

### FastStatus

[`pub struct FastStatus`](../lib/jetstream/fast_control.blood#L20)

Counters refer to the batch sequence, not to the stream sequence. Gap/error reports are advisory and may themselves be lost in transit.

- `sent: u64 = 0`
- `acknowledged: u64 = 0`
- `flow: u64 = 0`
- `gaps: u64 = 0`
- `rejected: u64 = 0`
- `last_error: std.Option<Error> = .None`
- `last_error_seq: u64 = 0`
- `pings: u64 = 0`
- `closed: bool = false`

### Fetch

[`pub linear struct Fetch`](../lib/jetstream/pull.blood#L20) · [Methods](api.md#fetch)

All fields are private.

### FetchOptions

[`pub struct FetchOptions`](../lib/jetstream/pull.blood#L5) · [Methods](api.md#fetchoptions)

Fetch durations are milliseconds. Omit heartbeat_ms for the default (five seconds for waits of ten seconds or more). Some(0) disables it.

- `batch: u64 = 1`
- `max_bytes: u64 = 0`
- `wait_ms: u64 = 5000`
- `deadline_ns: u64 = std.u64.MAX` — Optional absolute monotonic cutoff for the complete local operation.
- `no_wait: bool = false`
- `heartbeat_ms: std.Option<u64> = .None`
- `min_pending: u64 = 0`
- `min_ack_pending: u64 = 0`
- `pin_id: str = ""`
- `group: str = ""`
- `priority: u8 = 0`

### FetchParameters

[`pub struct FetchParameters`](../lib/jetstream/deadlines.blood#L49)

- `context: std.Option<RequestContext> = .None`
- `max_wait_ns: std.Option<i64> = .None`
- `max_bytes: std.Option<i64> = .None`
- `heartbeat_ms: std.Option<i64> = .None`

### GetOptions

[`pub struct GetOptions`](../lib/jetstream/stored.blood#L18)

- `seq: u64 = 0`
- `last_by_subj: str = ""`
- `next_by_subj: str = ""`
- `start_time: std.Option<str> = .None`

### GobField

[`pub struct GobField`](../lib/codec/gob/types.blood#L31)

- `name: str`
- `type_id: u64`

### GobMember

[`pub struct GobMember`](../lib/codec/gob/types.blood#L40)

- `index: u64`
- `value: GobValue`

### GobPair

[`pub struct GobPair`](../lib/codec/gob/types.blood#L41)

- `key: GobValue`
- `value: GobValue`

### GobRecord

[`pub struct GobRecord`](../lib/codec/gob/types.blood#L12) · [Methods](api.md#gobrecord)

- `types: std.Vec<GobType> = []`
- `type_id: u64`
- `value: GobValue`

### GobType

[`pub struct GobType`](../lib/codec/gob/types.blood#L18)

- `id: u64`
- `name: str`
- `shape: GobShape`

### Header

[`pub struct Header`](../lib/core/headers.blood#L4)

- `name: str`
- `value: str`

### Headers

[`pub struct Headers`](../lib/core/headers.blood#L12) · [Methods](api.md#headers)

Original case, insertion order and duplicate values are preserved. Status and description come from the first line of a NATS/1.0 header block.

- `fields: std.Vec<Header> = []`
- `explicit: bool = false` — Emit an empty NATS/1.0 header block instead of a plain PUB.
- `status: u16 = 0` — Three-digit NATS/1.0 status code, or zero for application data.
- `description: str = ""`

### JetStream

[`pub struct JetStream`](../lib/jetstream/api.blood#L5) · [Methods](api.md#jetstream)

A JetStream context is inexpensive, reusable and independent of the socket. All duration fields in JetStream wire types use integer nanoseconds.

- `prefix: str = "$$JS.API"`
- `route: ApiRoute = .Default` — How to represent the resolved prefix when taking an options snapshot.
- `trace: TraceOptions = TraceOptions {}`
- `timeout_ms: u64 = 5000`
- `ack_timeout_ms: std.Option<u64> = .None` — None follows timeout_ms. Zero disables expiry for individual async tickets.
- `publish_retries: u64 = 2`
- `retry_wait_ms: u64 = 250`
- `max_pending: u64 = 4000`
- `max_retry_bytes: u64 = 67108864` — Per-publisher budget for retained subjects, data and headers. Charge the larger of the encoded headers and their in-memory representation.
- `retain_published: bool = false` — Keep an owned message until its async result is collected. The same max_retry_bytes budget covers this and retry retention together.
- `max_direct_bytes: u64 = 67108864` — Hard limit for direct batch results, including the response headers.

### JetStreamClient

[`pub linear struct JetStreamClient`](../lib/jetstream/options.blood#L69) · [Methods](api.md#jetstreamclient)

A context bound to one owned client. into_client returns ownership to the caller. The view is available even when no request is in progress.

Other fields are private.

- `context: JetStream`

### JetStreamOptions

[`pub struct JetStreamOptions`](../lib/jetstream/options.blood#L15)

Configuration before resolving a domain or custom API prefix. Leave both empty for the default JetStream API on the connected account.

- `api_prefix: str = ""`
- `domain: str = ""`
- `timeout_ms: u64 = 5000`
- `ack_timeout_ms: std.Option<u64> = .None`
- `publish_retries: u64 = 2`
- `retry_wait_ms: u64 = 250`
- `max_pending: u64 = 4000`
- `max_retry_bytes: u64 = 67108864`
- `retain_published: bool = false`
- `max_direct_bytes: u64 = 67108864`
- `trace: TraceOptions = TraceOptions {}`

### JsonValue

[`pub struct JsonValue<T>`](../lib/codec/encoding.blood#L91)

Opt a user-defined Json type into the runtime encoder.

- `value: T`

### KeyLister

[`pub linear struct KeyLister`](../lib/kv/list.blood#L5) · [Methods](api.md#keylister)

Streaming key enumeration reads only metadata and excludes tombstones. The caller can stop between keys without collecting the whole bucket.

All fields are private.

### KeySnapshot

[`pub struct KeySnapshot`](../lib/kv/snapshot.blood#L14)

- `revision: u64 = 0` — The server's high-water mark for these pages. Zero for no matches.
- `entries: std.Vec<KeyValueEntry> = []`

### KeySnapshotOptions

[`pub struct KeySnapshotOptions`](../lib/kv/snapshot.blood#L6)

Point-in-time reads with ADR-31 multi_last. History must still contain the requested versions. An empty filters list selects the whole bucket. The server can reject a wildcard matching more than 1024 subjects.

- `filters: std.Vec<str> = []`
- `up_to_revision: u64 = 0`
- `up_to_time: std.Option<str> = .None`
- `include_deleted: bool = false`
- `page_size: u64 = 256`

### KeyValue

[`pub struct KeyValue`](../lib/kv/bucket.blood#L25) · [Methods](api.md#keyvalue)

Other fields are private.

- `bucket: str`

### KeyValueConfig

[`pub struct KeyValueConfig`](../lib/kv/bucket.blood#L6)

- `bucket: str`
- `description: str = ""`
- `max_value_size: i64 = -1`
- `history: u64 = 1`
- `ttl: u64 = 0`
- `max_bytes: i64 = -1`
- `storage: Storage = .File`
- `num_replicas: u64 = 1`
- `placement: std.Option<Placement> = .None`
- `republish: std.Option<RePublish> = .None`
- `mirror: std.Option<StreamSource> = .None`
- `sources: std.Vec<StreamSource> = []`
- `compression: bool = false`
- `limit_marker_ttl: u64 = 0`
- `allow_msg_ttl: bool = false`
- `metadata: std.Map<str, str> = Map.new()`

### KeyValueEntry

[`pub struct KeyValueEntry`](../lib/kv/entry.blood#L6) · [Methods](api.md#keyvalueentry)

- `bucket: str`
- `key: str`
- `value: std.bytes.Bytes`
- `revision: u64`
- `created: std.time.Timestamp`
- `delta: u64 = 0`
- `operation: KeyValueOp`

### KeyValueStatus

[`pub struct KeyValueStatus`](../lib/kv/bucket.blood#L35) · [Methods](api.md#keyvaluestatus)

- `bucket: str`
- `values: u64`
- `bytes: u64`
- `history: i64`
- `ttl: u64`
- `info: StreamInfo`

### KeyWatcher

[`pub linear struct KeyWatcher`](../lib/kv/watch.blood#L32) · [Methods](api.md#keywatcher)

All fields are private.

### Listing

[`pub struct Listing<T>`](../lib/jetstream/listing.blood#L17) · [Methods](api.md#listing)

A lazy administrative listing. Each call to next returns one owned item. Only one page is buffered. No inbox or background job survives the call. A list is not a snapshot. The server's total may change between pages.

All fields are private.

### LostStreamData

[`pub struct LostStreamData`](../lib/jetstream/stream_config.blood#L119)

- `msgs: std.Vec<u64> = []`
- `bytes: u64 = 0`

### Message

[`pub struct Message`](../lib/core/protocol.blood#L4) · [Methods](api.md#message)

Owns both headers and payload, so a message may outlive the connection.

Other fields are private.

- `subject: str`
- `sid: u64 = 0`
- `reply: str = ""`
- `headers: Headers = Headers {}`
- `data: std.bytes.Bytes`

### MessageBatch

[`pub struct MessageBatch`](../lib/jetstream/pull.blood#L43) · [Methods](api.md#messagebatch)

- `messages: std.Vec<Message> = []`
- `bytes: u64 = 0`
- `pin_id: str = ""`
- `error: std.Option<Error> = .None`

### MessageChannel

[`pub struct MessageChannel`](../lib/core/channels.blood#L116) · [Methods](api.md#messagechannel)

An application-owned message channel. Its sender keeps the queue writable after the last subscription or its connection goes away. Pass channel.queue to either channel_subscribe variant.

Other fields are private.

- `queue: std.sync.Channel<Message>`

### MessageReceiver

[`pub struct MessageReceiver`](../lib/shared/receiver.blood#L24) · [Methods](api.md#messagereceiver)

A bounded multi-reader delivery queue. Run once in a scoped task. The task owns the cursor and performs all network work. Other tasks may call next, drain, stop or failure without locking that cursor.

All fields are private.

### Messages

[`pub linear struct Messages`](../lib/jetstream/messages.blood#L28) · [Methods](api.md#messages)

Continuous consumption with at most two in-flight pull requests. Ownership of each returned message passes to the caller. Deadlines are per next call.

Other fields are private.

- `initial_pending: u64 = 0`
- `consumer: Consumer`
- `delivered: u64 = 0`
- `recoveries: u64 = 0`

### MicroService

[`pub linear struct MicroService`](../lib/service/service.blood#L13) · [Methods](api.md#microservice)

Each instance subscribes independently to the global, service name and instance control subjects. Application endpoints use queue groups by default. Call release_service on the same client to retire all routes.

Other fields are private.

- `id: str`

### MigrationStatus

[`pub struct MigrationStatus`](../lib/jetstream/stream_config.blood#L166)

- `kind: str`
- `description: str`
- `err: str = ""`

### MsgMetadata

[`pub struct MsgMetadata`](../lib/jetstream/message.blood#L3) · [Methods](api.md#msgmetadata)

- `stream: str`
- `consumer: str`
- `domain: str = ""`
- `account_hash: str = ""`
- `num_delivered: u64`
- `stream_seq: u64`
- `consumer_seq: u64`
- `timestamp_ns: u64`
- `num_pending: u64`

### MsgMetadataView

[`pub struct MsgMetadataView`](../lib/jetstream/metadata.blood#L5)

Names borrow the ACK reply. Keep the message alive while using the view, or call metadata() to retain a record after releasing the message.

- `stream: view str`
- `consumer: view str`
- `domain: view str`
- `account_hash: view str`
- `num_delivered: u64`
- `stream_seq: u64`
- `consumer_seq: u64`
- `timestamp_ns: u64`
- `num_pending: u64`

### NextOptions

[`pub struct NextOptions`](../lib/jetstream/deadlines.blood#L5)

Choose the caller's absolute deadline or a relative wait, never both.

- `context: std.Option<RequestContext> = .None`
- `max_wait_ms: std.Option<i64> = .None`

### NotCallable

[`pub struct NotCallable`](../lib/codec/callback.blood#L18)

A value or channel was supplied where a function was expected. This is a wiring error, separate from subscription failures.

### ObjectInfo

[`pub struct ObjectInfo`](../lib/object/store.blood#L71) · [Methods](api.md#objectinfo)

- `meta: ObjectMeta`
- `bucket: str`
- `nuid: str`
- `size: u64 = 0`
- `chunks: u64 = 0`
- `mtime: str = "0001-01-01T00:00:00Z"`
- `digest: str = ""`
- `deleted: bool = false`

### ObjectLink

[`pub struct ObjectLink`](../lib/object/store.blood#L50)

- `bucket: str`
- `name: str = ""`

### ObjectMeta

[`pub struct ObjectMeta`](../lib/object/store.blood#L62)

- `name: str`
- `description: str = ""`
- `headers: std.Map<str, std.Vec<str>> = Map.new()`
- `metadata: std.Map<str, str> = Map.new()`
- `options: ObjectMetaOptions = ObjectMetaOptions {}`

### ObjectMetaOptions

[`pub struct ObjectMetaOptions`](../lib/object/store.blood#L56)

- `link: std.Option<ObjectLink> = .None`
- `max_chunk_size: u64 = 0`

### ObjectReader

[`pub linear struct ObjectReader`](../lib/object/download.blood#L5) · [Methods](api.md#objectreader)

A chunk reader verifies length, count and SHA-256 before returning the last chunk. Treat earlier chunks as provisional until verified is true.

Other fields are private.

- `info: ObjectInfo`
- `bytes_read: u64 = 0`
- `chunks_read: u64 = 0`
- `verified: bool = false`

### ObjectStore

[`pub struct ObjectStore`](../lib/object/store.blood#L18) · [Methods](api.md#objectstore)

Other fields are private.

- `bucket: str`

### ObjectStoreConfig

[`pub struct ObjectStoreConfig`](../lib/object/store.blood#L6)

- `bucket: str`
- `description: str = ""`
- `max_age: u64 = 0`
- `max_bytes: i64 = -1`
- `storage: Storage = .File`
- `num_replicas: u64 = 1`
- `placement: std.Option<Placement> = .None`
- `compression: bool = false`
- `metadata: std.Map<str, str> = Map.new()`

### ObjectStoreStatus

[`pub struct ObjectStoreStatus`](../lib/object/store.blood#L42) · [Methods](api.md#objectstorestatus)

- `bucket: str`
- `size: u64`
- `sealed: bool`
- `info: StreamInfo`

### ObjectWatcher

[`pub linear struct ObjectWatcher`](../lib/object/watch.blood#L8) · [Methods](api.md#objectwatcher)

All fields are private.

### ObjectWriter

[`pub linear struct ObjectWriter`](../lib/object/upload.blood#L6) · [Methods](api.md#objectwriter)

A streaming upload. Write as many byte slices as needed, finish once, and always release_upload. Releasing without finishing discards the private chunks and leaves the previous object visible.

All fields are private.

### Options

[`pub struct Options`](../lib/core/options.blood#L34) · [Methods](api.md#options)

All timeout and interval values are in milliseconds.

- `primary: str = ""` — Try this URL before the backup pool, even when randomize is on.
- `provider: std.Option<Provider> = .None` — Delegate connection setup to the application's TransportProvider layer.
- `dialer: std.Option<TcpDialer> = .None` — Timeout and address-family fallback policy for TCP dialing.
- `multipath: std.Option<bool> = .None` — Request or disable Multipath TCP. None leaves the choice to the dialer.
- `require_provider_tls: bool = false` — Accept only a verified TLS stream from TransportProvider. Reject an unverified socket before sending protocol data.
- `servers: std.Vec<str> = []` — One or more seed URLs. Entries can contain comma-separated lists. With no seeds or primary, connect to DEFAULT_URL.
- `name: str = ""` — Client name reported to the broker.
- `user: str = ""` — Username for password authentication. Use a verified connection.
- `password: str = ""` — Password paired with user. Do not log this value.
- `token: str = ""` — Bearer token. Choose this or user and password.
- `identity: Identity = .None` — File, memory or layer-based credentials. Use without user, password or token.
- `tls: TlsOptions = TlsOptions {}` — Peer verification, client certificates and TLS handshake policy.
- `websocket: WebSocketOptions = WebSocketOptions {}` — HTTP upgrade settings for ws and wss connections.
- `no_echo: bool = false` — Ask the server to suppress this connection's own publications.
- `filter_subject: str = ""` — Invoke MessageFilter on this exact inbound subject. Empty disables filtering.
- `permission_err_on_subscribe: bool = false` — Fail reads on public subscriptions once the server reports a denial.
- `legacy_requests: bool = false` — Create a reply subscription per request instead of using the shared wildcard inbox.
- `skip_subject_validation: bool = false` — Skip literal-token checks on publication. Control bytes and the maximum control-line size are always checked.
- `reconnect_on_flusher_error: bool = false` — Reconnect on a background plain TCP write timeout even if no bytes were sent.
- `pedantic: bool = false` — Request the server's strict protocol checks.
- `verbose: bool = false` — Request server confirmations for successful protocol operations.
- `inbox_prefix: str = "_INBOX"` — Literal subject prefix for generated reply inboxes, at most 1,024 bytes.
- `connect_timeout_ms: u64 = 2000` — Time budget for a connection attempt, from 1 ms to one day.
- `timeout_ms: u64 = 5000` — Default timeout for operations such as flushing and draining, from 1 ms to one day.
- `write_timeout_ms: u64 = 5000` — Maximum time per socket write, from 1 ms to one day. A caller may set an earlier deadline.
- `ping_interval_ms: u64 = 120000` — Interval between client heartbeats. Zero disables periodic client PINGs.
- `max_pings: i64 = 2` — Unanswered periodic PING limit. Application flushes do not count. Negative marks the connection stale at the first heartbeat. Zero is invalid.
- `no_callbacks_after_client_close: bool = false` — Suppress close notifications for an application-initiated shutdown.
- `write_buffer: u64 = 32768` — Send buffered output at this many bytes. Zero sends each publication immediately.
- `read_buffer: u64 = 65536` — Initial receive buffer size in bytes. Must be positive and at most 64 MiB.
- `max_payload: u64 = 67108864` — Local message limit in bytes including headers. At most 64 MiB. A broker can require less.
- `pending_messages: u64 = 500000` — Default message limit per subscription. Zero disables this limit.
- `subscription_ack_limit: u64 = 65536` — Default in-flight message limit for managed JetStream subscriptions.
- `pending_bytes: u64 = 67108864` — Default queued payload and header bytes per subscription. Zero disables this limit.
- `max_pending_memory: u64 = 268435456` — Aggregate byte budget for subscription queues and unfinished shared fetches. Includes message slots and reserved payload capacity. Zero disables it.
- `max_reconnect: u64 = 60` — Retry limit per server. Zero disables automatic reconnection.
- `reconnect_buffer: u64 = 8388608` — Byte limit for complete offline publication frames. Zero disables buffering.
- `allow_final_reconnect_frame: bool = false` — Check the offline byte limit before the next publication, as in Go. One complete frame may then extend the buffer past the limit.
- `reconnect_wait_ms: u64 = 2000` — Base delay between rounds of reconnect attempts.
- `reconnect_jitter_ms: u64 = 100` — Maximum random delay added to a reconnect wait without TLS.
- `reconnect_tls_jitter_ms: u64 = 1000` — Maximum random delay added to a reconnect wait when TLS is enabled.
- `ignore_auth_error_abort: bool = false` — Keep trying a server after it repeats the same authentication error.
- `ignore_discovered: bool = false` — Use only the configured pool, ignoring advertised peers.
- `randomize: bool = true` — Shuffle backup server addresses on startup and discovery.
- `retry_on_failed_connect: bool = false` — Apply the retry policy when no seed connects on the initial round.

### OrderedConfig

[`pub struct OrderedConfig`](../lib/jetstream/ordered.blood#L6)

Ordered consumers are ephemeral, single-replica and memory-backed. They detect gaps using consumer sequence, since filters may skip stream entries.

- `filter_subjects: std.Vec<str> = []`
- `deliver_policy: DeliverPolicy = .All`
- `opt_start_seq: u64 = 0`
- `opt_start_time: std.Option<str> = .None`
- `replay_policy: ReplayPolicy = .Instant` — Push delivery supports original timing. Ordered pull cursors use immediate replay on both creation and recovery, matching nats.go.
- `inactive_threshold: u64 = 300000000000`
- `headers_only: bool = false`
- `metadata: std.Map<str, str> = Map.new()`
- `name_prefix: str = ""`

### OrderedConsumer

[`pub linear struct OrderedConsumer`](../lib/jetstream/ordered_consumer.blood#L6) · [Methods](api.md#orderedconsumer)

A reusable, single-owner ordered pull cursor. Sequential calls retain the server consumer while its delivery sequence is intact. Replacements start after the last message returned to the application.

All fields are private.

### OrderedPush

[`pub linear struct OrderedPush`](../lib/jetstream/ordered_push.blood#L83) · [Methods](api.md#orderedpush)

One push delivery sequence, owned by this connection. The inbox and consumer name change together on recovery. Always release_ordered_push.

All fields are private.

### OrderedPushOptions

[`pub struct OrderedPushOptions`](../lib/jetstream/ordered_push.blood#L7)

Flow-controlled, ephemeral push delivery. max_recoveries bounds the number of replacements in one next call. The same absolute deadline covers all attempts. A value of zero reports gaps without retrying.

- `heartbeat_ms: u64 = 500`
- `max_recoveries: u64 = 16`

### OrderedReceiver

[`pub struct OrderedReceiver`](../lib/shared/ordered_receiver.blood#L13) · [Methods](api.md#orderedreceiver)

A scoped ordered push reader. Its task services heartbeats while the caller is idle. Once the channel fills, the task pauses until the application consumes data or closes the reader.

All fields are private.

### OrderedRequest

[`pub struct OrderedRequest`](../lib/shared/ordered_handle.blood#L6)

A receipt for one in-flight ordered pull. It is scoped to the private inbox of that request. Old receipts cannot read or cancel a newer pull.

All fields are private.

### PeerInfo

[`pub struct PeerInfo`](../lib/jetstream/stream_config.blood#L141)

- `name: str = ""`
- `current: bool = false`
- `offline: bool = false`
- `active: i64 = 0`
- `lag: u64 = 0`
- `peer: str = ""`
- `pending: bool = false`

### PendingLimits

[`pub struct PendingLimits`](../lib/core/subscription.blood#L4) · [Methods](api.md#pendinglimits)

- `messages: u64 = 500000`
- `bytes: u64 = 67108864`

### Placement

[`pub struct Placement`](../lib/jetstream/stream_config.blood#L37)

- `cluster: str = ""`
- `tags: std.Vec<str> = []`

### PriorityGroupState

[`pub struct PriorityGroupState`](../lib/jetstream/consumer_config.blood#L67)

- `group: str`
- `pinned_client_id: str = ""`
- `pinned_ts: str = ""`

### ProtoField

[`pub struct ProtoField`](../lib/codec/protobuf.blood#L7) · [Methods](api.md#protofield)

- `number: u32`
- `value: ProtoValue`

### ProtoMessage

[`pub struct ProtoMessage`](../lib/codec/protobuf.blood#L6) · [Methods](api.md#protomessage)

Schema-independent proto3 records. Length-delimited values may be text, raw bytes, an embedded message or packed values, according to the schema. Field order and repetitions survive a decode and re-encode.

- `fields: std.Vec<ProtoField> = []`

### ProvidedTransport

[`pub linear struct ProvidedTransport`](../lib/core/provider.blood#L22)

A provider may return a connected stream before or after verified TLS.

All fields are private.

### PubAck

[`pub struct PubAck`](../lib/jetstream/publish.blood#L4)

- `stream: str`
- `seq: u64`
- `duplicate: bool = false`
- `domain: str = ""`
- `value: str = ""`
- `batch: str = ""`
- `count: u64 = 0`

### PubAckFuture

[`pub linear struct PubAckFuture`](../lib/shared/publisher/future.blood#L5) · [Methods](api.md#pubackfuture)

One result from a PublishQueue. It can outlive the queue. Releasing this handle discards the result without retracting the publication.

Other fields are private.

- `ticket: u64`

### PublishOptions

[`pub struct PublishOptions`](../lib/jetstream/publish.blood#L25) · [Methods](api.md#publishoptions)

- `headers: Headers = Headers {}`
- `msg_id: str = ""`
- `expected_stream: str = ""`
- `expected_last_seq: std.Option<u64> = .None`
- `expected_last_subject_seq: std.Option<u64> = .None`
- `expected_subject: str = ""`
- `expected_last_msg_id: str = ""`
- `ttl: str = ""`
- `rollup: str = ""`
- `schedule: std.Option<Schedule> = .None`
- `increment: std.Option<i64> = .None`
- `retry_attempts: std.Option<u64> = .None` — Override the context only for definite 503 No Responders failures.
- `retry_wait_ms: std.Option<u64> = .None`

### PublishParameters

[`pub struct PublishParameters`](../lib/jetstream/publish_options.blood#L7)

Publication parameters accepted from dynamically configured producers. Signed retry settings override their counterparts in options. A stall wait is meaningful only for an asynchronous publisher, and context controls a synchronous publication from submission through all retries.

- `options: PublishOptions = PublishOptions {}`
- `context: std.Option<RequestContext> = .None`
- `ack_wait_ns: std.Option<i64> = .None`
- `retry_attempts: std.Option<i64> = .None`
- `retry_wait_ms: std.Option<i64> = .None`
- `stall_ms: std.Option<i64> = .None`

### PublishQueue

[`pub struct PublishQueue`](../lib/shared/publisher/queue.blood#L28) · [Methods](api.md#publishqueue)

A bounded, multi-producer asynchronous publisher. Fork run once, use publish from any task, then close, join, and release_publish_queue. Pending and byte limits include both queued and in-flight publications.

All fields are private.

### PublishResult

[`pub struct PublishResult`](../lib/jetstream/tickets.blood#L20) · [Methods](api.md#publishresult)

Other fields are private.

- `ticket: u64`
- `result: std.Result<PubAck, Error>`

### PullConsumer

[`pub struct PullConsumer`](../lib/jetstream/pull_consumer.blood#L5) · [Methods](api.md#pullconsumer)

A reusable pull consumer handle. Repeated fetches remember the pin ID assigned to this worker. Bind a separate handle per independent worker.

Other fields are private.

- `key: Consumer`

### PullSubscription

[`pub linear struct PullSubscription`](../lib/jetstream/pull_subscription.blood#L7) · [Methods](api.md#pullsubscription)

A long-lived pull delivery inbox. Use this when a separate producer requests messages on the consumer's NEXT subject, or when queued data must remain readable after drain. For independent concurrent requests, use PullConsumer.start_fetch and its private inbox per request.

All fields are private.

### PurgeOptions

[`pub struct PurgeOptions`](../lib/jetstream/stream_config.blood#L235)

- `seq: u64 = 0`
- `filter: str = ""`
- `keep: u64 = 0`

### PushConsumer

[`pub struct PushConsumer`](../lib/jetstream/push_consumer.blood#L4) · [Methods](api.md#pushconsumer)

Reusable metadata handle, distinct from the local delivery subscription.

Other fields are private.

- `key: Consumer`

### PushOptions

[`pub struct PushOptions`](../lib/jetstream/subscription.blood#L7)

Settings for the subscription-oriented API. Unlike a raw bind, a managed push subscribes before creation, acknowledges successful callbacks, and owns the consumer it created until unsubscribe or drain.

- `manual_ack: bool = false`
- `bind_only: bool = false` — Require a pre-existing consumer. Never delete a borrowed consumer.
- `skip_lookup: bool = false` — With bind_only, use the supplied delivery subject without INFO. Otherwise send a create-or-update request without a preceding lookup.

### PushSubscription

[`pub linear struct PushSubscription`](../lib/jetstream/push.blood#L5) · [Methods](api.md#pushsubscription)

A push inbox is registered before consumer creation so immediate deliveries can be queued while the JetStream API replies.

Other fields are private.

- `sid: u64`
- `consumer: Consumer`

### RePublish

[`pub struct RePublish`](../lib/jetstream/stream_config.blood#L30)

- `src: str = ""`
- `dest: str`
- `headers_only: bool = false`

### ReconnectChoice

[`pub struct ReconnectChoice`](../lib/core/reconnect_policy.blood#L6)

The index is into the credential-free list passed to choose. Each entry is eligible for at least one more attempt. Delays are in milliseconds.

- `index: u64`
- `delay_ms: u64 = 0`

### Replies

[`pub linear struct Replies`](../lib/core/replies.blood#L14) · [Methods](api.md#replies)

All fields are private.

### ReplyOptions

[`pub struct ReplyOptions`](../lib/core/replies.blood#L6) · [Methods](api.md#replyoptions)

A bounded scatter/gather request. The idle timer starts with the first reply. Zero disables it, leaving the overall timeout and count limit.

- `limit: u64 = 1024`
- `max_bytes: u64 = 16777216`
- `timeout_ms: u64 = 1000`
- `idle_ms: u64 = 100`
- `stop_on_empty: bool = false`

### Request

[`pub struct Request`](../lib/core/request.blood#L5)

A single response, routed by SID. A unique inbox prevents late replies from completing another request. Finish or cancel it on the same Client.

Other fields are private.

- `sid: u64`
- `reply: str`

### Schedule

[`pub struct Schedule`](../lib/jetstream/publish.blood#L16) · [Methods](api.md#schedule)

A schedule can be "@at &lt;RFC3339&gt;", "@every &lt;duration&gt;", or a cron expression. TTL fields accept JetStream duration strings or "never".

- `pattern: str`
- `target: str`
- `source: str = ""`
- `ttl: str = ""`
- `time_zone: str = ""`
- `rollup: bool = false`

### SequenceInfo

[`pub struct SequenceInfo`](../lib/jetstream/consumer_config.blood#L60)

- `consumer_seq: u64 = 0`
- `stream_seq: u64 = 0`
- `last_active: std.Option<str> = .None`

### Server

[`pub struct Server`](../lib/core/pool.blood#L125)

- `url: str`
- `discovered: bool`
- `connected: bool`
- `did_connect: bool`
- `reconnects: u64`
- `last_error: std.Option<Error>`

### ServerInfo

[`pub struct ServerInfo`](../lib/core/handshake.blood#L4) · [Methods](api.md#serverinfo)

Public, credential-free subset of the most recent server INFO.

Other fields are private.

- `id: str = ""`
- `name: str = ""`
- `version: str = ""`
- `host: str = ""`
- `port: u64 = 0`
- `client_id: u64 = 0`
- `client_ip: str = ""`
- `cluster: str = ""`
- `domain: str = ""`
- `account: str = ""`
- `system_account: bool = false`
- `protocol: u64 = 0`
- `max_payload: u64 = 0`
- `headers: bool = false`
- `auth_required: bool = false`
- `websocket: bool = false`
- `compression: bool = false`
- `tls_version: str = ""`
- `tls_required: bool = false`
- `tls_available: bool = false`
- `jetstream: bool = false`
- `api_level: u64 = 0`
- `lame_duck: bool = false`
- `connect_urls: std.Vec<str> = []`

### ServiceConfig

[`pub struct ServiceConfig`](../lib/service/types.blood#L16)

- `name: str`
- `version: str`
- `description: str = ""`
- `metadata: std.Map<str, str> = Map.new()`
- `queue_group: str = "q"`
- `endpoint: std.Option<EndpointConfig> = .None` — Register this endpoint atomically with the control subscriptions.

### ServiceError

[`pub struct ServiceError`](../lib/service/request.blood#L3)

- `code: str`
- `description: str`

### ServiceFailure

[`pub struct ServiceFailure`](../lib/service/error.blood#L6) · [Methods](api.md#servicefailure)

Connection failure associated with a service route. A remote error reply uses ServiceError instead. Preserve the typed cause for callers that need the subscription ID or the server's status codes.

- `subject: str`
- `description: str`
- `cause: std.Option<Error> = .None`

### ServiceGroup

[`pub struct ServiceGroup`](../lib/service/types.blood#L49) · [Methods](api.md#servicegroup)

- `prefix: str`
- `queue_group: std.Option<str> = .None`

### ServiceIdentity

[`pub struct ServiceIdentity`](../lib/service/types.blood#L67)

- `name: str`
- `id: str`
- `version: str`
- `metadata: std.Option<std.Map<str, str>> = .None`

### ServiceInfo

[`pub struct ServiceInfo`](../lib/service/types.blood#L89)

- `response_type: str = "io.nats.micro.v1.info_response"`
- `identity: ServiceIdentity`
- `description: str`
- `endpoints: std.Vec<EndpointInfo> = []`

### ServiceNotifications

[`pub struct ServiceNotifications`](../lib/service/registry.blood#L6)

Connection-level service notification state. A subscription group appears here only after all its control routes are installed.

- `services: u64`
- `on_close: bool`
- `on_error: bool`

### ServiceObserver

[`pub struct ServiceObserver`](../lib/service/notifications.blood#L38) · [Methods](api.md#serviceobserver)

Dedicated queue for a service's connection notifications. Start run() in one scoped task. Stop and join the task before releasing the observer and its pool. Hooks execute outside all client and pool locks.

All fields are private.

### ServicePing

[`pub struct ServicePing`](../lib/service/types.blood#L75)

- `response_type: str = "io.nats.micro.v1.ping_response"`
- `identity: ServiceIdentity`

### ServicePool

[`pub struct ServicePool`](../lib/service/pool.blood#L15) · [Methods](api.md#servicepool)

One service instance with shared routes and concurrent workers. Fork one serve() call per worker. Each task can provide its own handler. The driver owns the only pending queue. Completions can be out of order.

All fields are private.

### ServiceReply

[`pub struct ServiceReply`](../lib/service/request.blood#L23) · [Methods](api.md#servicereply)

- `headers: Headers = Headers {}`
- `data: std.bytes.Bytes = std.bytes.Bytes.new()`
- `silent: bool = false`

### ServiceRequest

[`pub linear struct ServiceRequest`](../lib/service/request.blood#L15)

Other fields are private.

- `endpoint: str`
- `message: Message`

### ServiceStats

[`pub struct ServiceStats`](../lib/service/types.blood#L110)

- `response_type: str = "io.nats.micro.v1.stats_response"`
- `identity: ServiceIdentity`
- `started: str`
- `endpoints: std.Vec<EndpointStats> = []`

### SharedAsyncPublisher

[`pub linear struct SharedAsyncPublisher`](../lib/shared/async_publish.blood#L5) · [Methods](api.md#sharedasyncpublisher)

A bounded pipeline on a shared connection. Keep this linear handle in one task. Other tasks can open their own pipelines on the same driver.

All fields are private.

### SharedAtomicBatch

[`pub linear struct SharedAtomicBatch`](../lib/shared/atomic.blood#L5) · [Methods](api.md#sharedatomicbatch)

A batch is bound to the driver session that opened its reply inbox. Send failures close it. A lost commit reply is never retried.

All fields are private.

### SharedClient

[`pub struct SharedClient`](../lib/shared/channel.blood#L5) · [Methods](api.md#sharedclient)

Thread-safe facade for one connection. Start exactly one run() in a scoped task, call stop() before joining it, then release_shared().

All fields are private.

### SharedFastBatch

[`pub linear struct SharedFastBatch`](../lib/shared/fast.blood#L5) · [Methods](api.md#sharedfastbatch)

A single fast-ingest batch bound to one connection generation. Release this handle even after an error. Release cannot roll back data.

All fields are private.

### SharedFetch

[`pub linear struct SharedFetch`](../lib/shared/fetch.blood#L12) · [Methods](api.md#sharedfetch)

A streaming pull owned by one application task. The shared driver continues to service other calls between messages. Always release it.

All fields are private.

### SharedJetStream

[`pub struct SharedJetStream`](../lib/shared/jetstream.blood#L5) · [Methods](api.md#sharedjetstream)

JetStream over the Messaging service. Independent calls can run in parallel on one driver. Configuration is separate from connection lifetime.

- `context: JetStream = JetStream {}`

### SharedKeyLister

[`pub linear struct SharedKeyLister`](../lib/shared/kv/list.blood#L5) · [Methods](api.md#sharedkeylister)

Incremental key-only snapshots. Stop early or read to .None, then release_shared_key_lister to remove the ordered consumer on the broker.

All fields are private.

### SharedKeyValue

[`pub struct SharedKeyValue`](../lib/shared/kv/bucket.blood#L4) · [Methods](api.md#sharedkeyvalue)

A bucket backed by the Messaging layer installed in the caller's scope.

All fields are private.

### SharedKeyWatcher

[`pub linear struct SharedKeyWatcher`](../lib/shared/kv/watch.blood#L3) · [Methods](api.md#sharedkeywatcher)

All fields are private.

### SharedManagedPush

[`pub struct SharedManagedPush`](../lib/shared/managed_push.blood#L6) · [Methods](api.md#sharedmanagedpush)

One callback worker on a shared connection. Any task can initiate a drain, including while a callback is blocked. Only the worker retires the owned consumer, after the last callback and its acknowledgement.

All fields are private.

### SharedMessages

[`pub linear struct SharedMessages`](../lib/shared/messages.blood#L7) · [Methods](api.md#sharedmessages)

An iterator backed by the shared driver. A backlog is read in bounded batches. When caught up, a single waiting pull returns as soon as the first message arrives, including on an otherwise quiet subscription. Setting either prefetch threshold enables streaming with two inboxes.

Other fields are private.

- `consumer: Consumer`
- `initial_pending: u64 = 0`
- `delivered: u64 = 0`
- `recoveries: u64 = 0`

### SharedObjectReader

[`pub linear struct SharedObjectReader`](../lib/shared/object/download.blood#L4) · [Methods](api.md#sharedobjectreader)

The final chunk is returned only after the full digest has matched.

Other fields are private.

- `info: ObjectInfo`
- `bytes_read: u64 = 0`
- `chunks_read: u64 = 0`
- `verified: bool = false`

### SharedObjectStore

[`pub struct SharedObjectStore`](../lib/shared/object/store.blood#L5) · [Methods](api.md#sharedobjectstore)

Object operations use the Messaging layer in scope. The bucket remains a value callers can borrow from concurrent tasks.

All fields are private.

### SharedObjectWatcher

[`pub linear struct SharedObjectWatcher`](../lib/shared/object/watch.blood#L3) · [Methods](api.md#sharedobjectwatcher)

All fields are private.

### SharedObjectWriter

[`pub linear struct SharedObjectWriter`](../lib/shared/object/upload.blood#L5) · [Methods](api.md#sharedobjectwriter)

Pipeline up to 16 unacknowledged chunks on this connection. Publish the metadata only after collecting a valid acknowledgment for every chunk.

All fields are private.

### SharedOptions

[`pub struct SharedOptions`](../lib/shared/budget.blood#L6)

The command budget covers queued publications and requests, including spare payload capacity. Server deliveries use Options.pending_&#42; separately.

- `capacity: u64 = 1024` — Number of waiting commands, from 1 through 65,536.
- `timeout_ms: u64 = 5000` — Default shared operation timeout in milliseconds, from 1 through 86,400,000.
- `max_queued_bytes: u64 = 67108864` — Positive reservation limit for command data. Exceeding it returns Busy.

### SharedOrderedConsumer

[`pub struct SharedOrderedConsumer`](../lib/shared/ordered_handle.blood#L19) · [Methods](api.md#sharedorderedconsumer)

Share a cursor between tasks while keeping at most one outstanding request. The mutex is only ever acquired with try_with. A competing operation returns Busy immediately, even during a network round trip.

All fields are private.

### SharedOrderedPush

[`pub linear struct SharedOrderedPush`](../lib/shared/ordered_push.blood#L5) · [Methods](api.md#sharedorderedpush)

Ordered push delivery over a shared connection. One task owns the cursor. Other tasks can continue using the driver during a reset.

All fields are private.

### SharedPullConsumer

[`pub struct SharedPullConsumer`](../lib/shared/cache.blood#L60) · [Methods](api.md#sharedpullconsumer)

Share a consumer's information across readers without sharing any individual worker's pin or cursor.

All fields are private.

### SharedPushSubscription

[`pub linear struct SharedPushSubscription`](../lib/shared/push.blood#L5) · [Methods](api.md#sharedpushsubscription)

A push subscription with a private delivery inbox on the shared driver. Release stops local delivery. Durable consumer state remains on the server.

Other fields are private.

- `consumer: Consumer`

### SharedReplies

[`pub linear struct SharedReplies`](../lib/shared/replies.blood#L5) · [Methods](api.md#sharedreplies)

Multiple replies are isolated from the public subscription queue and the single-response wildcard request inbox.

All fields are private.

### SharedRequest

[`pub linear struct SharedRequest`](../lib/shared/request.blood#L6) · [Methods](api.md#sharedrequest)

An independent one-shot response slot. Submitting it does not start a task. Bound the number of handles the application keeps, since a ready handle owns its response until it is consumed or released.

All fields are private.

### SharedStream

[`pub struct SharedStream`](../lib/shared/cache.blood#L25) · [Methods](api.md#sharedstream)

Share a stream cache across tasks. Snapshots are independent values.

All fields are private.

### SnapshotOptions

[`pub struct SnapshotOptions`](../lib/jetstream/backup.blood#L6)

Check stored message checksums by default. The server may cap chunk and window sizes. Leave window_size at zero to work with older servers.

- `no_consumers: bool = false`
- `check_messages: bool = true`
- `chunk_size: u64 = 131072`
- `window_size: u64 = 0`
- `max_bytes: u64 = 0` — Zero permits a stream of any size without accumulating it locally.

### Stats

[`pub struct Stats`](../lib/client.blood#L35)

- `in_msgs: u64 = 0` — Incoming message frames, including replies and internal deliveries.
- `in_bytes: u64 = 0` — Incoming payload and header bytes.
- `out_msgs: u64 = 0` — Publications accepted locally, including offline buffering. This is not a receipt.
- `out_bytes: u64 = 0` — Outgoing payload and header bytes.
- `reconnects: u64 = 0` — Successful reconnects.
- `dropped: u64 = 0` — Deliveries dropped locally due to queue limits.
- `pending_msgs: u64 = 0` — Messages currently waiting in subscription queues.
- `pending_bytes: u64 = 0` — Queued payload and header bytes.
- `pending_memory: u64 = 0` — Estimated bytes in subscription queues and unfinished driver fetches.
- `peak_pending_memory: u64 = 0` — High-water mark of pending_memory for this connection.
- `fetch_memory: u64 = 0` — Portion of pending_memory held in shared batches awaiting reply.
- `memory_drops: u64 = 0` — Subset of dropped due to the connection-wide memory budget.
- `lost_events: u64 = 0` — Notifications lost to bounded event queues.

### StoredMessage

[`pub struct StoredMessage`](../lib/jetstream/stored.blood#L5) · [Methods](api.md#storedmessage)

A snapshot read directly from a stream. Reading this does not advance a consumer or require an acknowledgment.

- `subject: str`
- `seq: u64`
- `time: str`
- `headers: Headers`
- `data: std.bytes.Bytes`

### Stores

[`pub struct Stores<T>`](../lib/jetstream/stores.blood#L55) · [Methods](api.md#stores)

Buffer a single server page, transferring each stream into the returned status. Subject filters alone can match unrelated streams on the account.

All fields are private.

### Stream

[`pub struct Stream`](../lib/jetstream/stream_handle.blood#L5) · [Methods](api.md#stream)

A stream name, context and last successful information response. No socket is held. Mutating the stream does not imply an extra info request.

All fields are private.

### StreamAlternate

[`pub struct StreamAlternate`](../lib/jetstream/stream_config.blood#L194)

- `name: str`
- `domain: str = ""`
- `cluster: str = ""`

### StreamConfig

[`pub struct StreamConfig`](../lib/jetstream/stream_config.blood#L74)

Stream wire configuration. Time fields are in nanoseconds. Negative limits use JetStream's unlimited sentinel.

- `name: str`
- `description: str = ""`
- `subjects: std.Vec<str> = []`
- `retention: RetentionPolicy = .Limits`
- `max_consumers: i64 = -1`
- `max_msgs: i64 = -1`
- `max_bytes: i64 = -1`
- `discard: DiscardPolicy = .Old`
- `discard_new_per_subject: bool = false`
- `max_age: u64 = 0`
- `max_msgs_per_subject: i64 = -1`
- `max_msg_size: i64 = -1`
- `storage: Storage = .File`
- `num_replicas: u64 = 1`
- `no_ack: bool = false`
- `duplicate_window: u64 = 0`
- `placement: std.Option<Placement> = .None`
- `mirror: std.Option<StreamSource> = .None`
- `sources: std.Vec<StreamSource> = []`
- `sealed: bool = false`
- `deny_delete: bool = false`
- `deny_purge: bool = false`
- `allow_rollup_hdrs: bool = false`
- `compression: Compression = .None`
- `first_seq: u64 = 0`
- `subject_transform: std.Option<SubjectTransform> = .None`
- `republish: std.Option<RePublish> = .None`
- `allow_direct: bool = false`
- `mirror_direct: bool = false`
- `consumer_limits: std.Option<StreamConsumerLimits> = .None`
- `metadata: std.Map<str, str> = Map.new()`
- `template_owner: str = ""`
- `allow_msg_ttl: bool = false`
- `subject_delete_marker_ttl: u64 = 0`
- `allow_msg_counter: bool = false`
- `allow_atomic: bool = false`
- `allow_msg_schedules: bool = false`
- `persist_mode: std.Option<PersistMode> = .None`
- `allow_batched: std.Option<bool> = .None` — Omit for servers without fast batch publishing. Strict 2.12 servers reject even an explicit false for this newer field.

### StreamConsumerLimits

[`pub struct StreamConsumerLimits`](../lib/jetstream/stream_config.blood#L66)

- `inactive_threshold: u64 = 0`
- `max_ack_pending: i64 = 0`

### StreamConsumerSource

[`pub struct StreamConsumerSource`](../lib/jetstream/stream_config.blood#L49)

- `name: str = ""`
- `deliver_subject: str = ""`

### StreamInfo

[`pub struct StreamInfo`](../lib/jetstream/stream_config.blood#L213)

- `config: StreamConfig`
- `created: str`
- `state: StreamState`
- `domain: str = ""`
- `cluster: std.Option<ClusterInfo> = .None`
- `mirror: std.Option<StreamSourceInfo> = .None`
- `sources: std.Vec<StreamSourceInfo> = []`
- `alternates: std.Vec<StreamAlternate> = []`
- `ts: str = ""`
- `total: u64 = 0`
- `offset: u64 = 0`

### StreamInfoOptions

[`pub struct StreamInfoOptions`](../lib/jetstream/stream_config.blood#L228)

- `deleted_details: bool = false`
- `subjects_filter: str = ""`
- `offset: u64 = 0`

### StreamPage

[`pub struct StreamPage`](../lib/jetstream/stream.blood#L106)

- `total: u64`
- `offset: u64`
- `limit: u64`
- `streams: std.Vec<StreamInfo> = []`
- `missing: std.Vec<str> = []`

### StreamSnapshot

[`pub struct StreamSnapshot`](../lib/jetstream/backup.blood#L35) · [Methods](api.md#streamsnapshot)

Store this manifest together with the raw snapshot bytes. Its digest detects corruption. Treat both files as trusted inputs to restore.

- `name: str`
- `bytes: u64`
- `digest: str`
- `manifest: str`

### StreamSource

[`pub struct StreamSource`](../lib/jetstream/stream_config.blood#L55) · [Methods](api.md#streamsource)

- `name: str`
- `opt_start_seq: u64 = 0`
- `opt_start_time: std.Option<str> = .None`
- `filter_subject: str = ""`
- `subject_transforms: std.Vec<SubjectTransform> = []`
- `external: std.Option<ExternalStream> = .None`
- `consumer: std.Option<StreamConsumerSource> = .None`

### StreamSourceInfo

[`pub struct StreamSourceInfo`](../lib/jetstream/stream_config.blood#L201)

- `name: str`
- `external: std.Option<ExternalStream> = .None`
- `lag: u64 = 0`
- `seq: u64 = 0`
- `active: i64 = 0`
- `error: str = "null"`
- `filter_subject: str = ""`
- `subject_transforms: std.Vec<SubjectTransform> = []`

### StreamState

[`pub struct StreamState`](../lib/jetstream/stream_config.blood#L125)

- `messages: u64 = 0`
- `bytes: u64 = 0`
- `first_seq: u64 = 0`
- `first_ts: str = ""`
- `last_seq: u64 = 0`
- `last_ts: str = ""`
- `consumer_count: u64 = 0`
- `deleted: std.Vec<u64> = []`
- `num_deleted: u64 = 0`
- `num_subjects: u64 = 0`
- `subjects: std.Map<str, u64> = Map.new()`
- `lost: std.Option<LostStreamData> = .None`

### SubjectTransform

[`pub struct SubjectTransform`](../lib/jetstream/stream_config.blood#L24)

- `src: str = ""`
- `dest: str`

### SubscriptionInfo

[`pub struct SubscriptionInfo`](../lib/core/subscribe.blood#L17)

Snapshot of an application subscription. Internal JetStream and request inboxes are not exposed as ordinary subscriptions.

- `sid: u64`
- `subject: str`
- `queue: str`
- `kind: SubscriptionType`
- `status: SubscriptionStatus`
- `stats: SubscriptionStats`

### SubscriptionOptions

[`pub struct SubscriptionOptions`](../lib/core/subscribe.blood#L5)

Apply custom limits before the first delivery. A nonzero auto_limit puts SUB and its corresponding UNSUB in the same protocol write.

- `subject: str`
- `queue: str = ""`
- `auto_limit: u64 = 0`
- `limits: std.Option<PendingLimits> = .None`

### SubscriptionPlan

[`pub struct SubscriptionPlan`](../lib/jetstream/subscription_plan.blood#L16) · [Methods](api.md#subscriptionplan)

A reusable subscription with explicit settings. When joining a durable, omitted policies inherit the server's values. Explicit defaults must match.

All fields are private.

### SubscriptionRef

[`pub struct SubscriptionRef`](../lib/shared/reference.blood#L97) · [Methods](api.md#subscriptionref)

Subscription IDs are scoped to the shared driver that issued them.

Other fields are private.

- `sid: u64 = 0`

### SubscriptionStats

[`pub struct SubscriptionStats`](../lib/core/subscription.blood#L20)

- `delivered: u64 = 0`
- `received: u64 = 0`
- `dropped: u64 = 0`
- `queued: u64 = 0`
- `queued_data: u64 = 0` — Messages with no status code or a nonempty payload. This excludes JetStream heartbeat and flow-control frames in the same inbox.
- `queued_data_bytes: u64 = 0`
- `bytes: u64 = 0`
- `pending_memory: u64 = 0` — Contribution to the connection's pending_memory estimate.
- `max_queued: u64 = 0`
- `max_bytes: u64 = 0`
- `auto_limit: u64 = 0`
- `denied: bool = false`
- `channel: bool = false`
- `listening: bool = false`
- `draining: bool = false`
- `limits: PendingLimits = PendingLimits {}`

### TcpDialer

[`pub struct TcpDialer`](../lib/core/dialer.blood#L18) · [Methods](api.md#tcpdialer)

Per-connection TCP policy. A copy retains the identity of the configured dialer. Zero timeout inherits the connection deadline. A negative delay disables dual-stack racing, zero uses 300 ms and a positive delay starts the other address family after that many milliseconds.

Other fields are private.

- `timeout_ms: u64`
- `fallback_delay_ms: i64`

### TcpRoutes

[`pub struct TcpRoutes`](../lib/core/dialer.blood#L46)

Ordered TCP targets for the client's connection poller. The first address determines the preferred family. A stalled connection can be interrupted by SharedClient.stop on either address family.

- `targets: std.Vec<std.sys.SocketAddr>`
- `multipath: bool = false`

### Tier

[`pub struct Tier`](../lib/jetstream/api.blood#L194)

- `memory: u64 = 0`
- `storage: u64 = 0`
- `reserved_memory: u64 = 0`
- `reserved_storage: u64 = 0`
- `streams: u64 = 0`
- `consumers: u64 = 0`
- `limits: AccountLimits = AccountLimits {}`

### TlsMaterial

[`pub struct TlsMaterial`](../lib/security/tls_credentials.blood#L6)

PEM-encoded trust anchors and optional mutual TLS credentials. A chain starts with the leaf certificate and includes its intermediates in order. The client clears the temporary private key buffer after every load.

- `roots: std.bytes.Bytes = std.bytes.Bytes.new()`
- `chain: std.bytes.Bytes = std.bytes.Bytes.new()`
- `key: std.bytes.Bytes = std.bytes.Bytes.new()`

### TlsOptions

[`pub struct TlsOptions`](../lib/security/tls.blood#L5)

TLS always verifies the peer. Providing any of these settings requires encryption, even when the server URL uses the nats:// scheme.

- `enabled: bool = false` — Require TLS on connections to the entire server pool.
- `handshake_first: bool = false` — Begin TLS before waiting for the initial NATS INFO frame.
- `require_tls13: bool = false` — Require TLS 1.3 or later.
- `ca_file: str = ""` — PEM trust roots, read at every handshake.
- `ca_files: std.Vec<str> = []` — Additional PEM trust root files. The default layer loads all configured files.
- `credentials: str = ""` — Identity name for a TlsCredentials layer. Mutually exclusive with file options.
- `cert_file: str = ""` — PEM client certificate chain for mutual TLS. Set with key_file.
- `key_file: str = ""` — PEM private key matching cert_file.
- `server_name: str = ""` — One DNS name or IP literal to verify. Empty uses the endpoint's TLS identity.

### TlsState

[`pub struct TlsState`](../lib/security/tls.blood#L28)

The server_name is the hostname or IP verified during the handshake. peer_sha256 is lowercase hex over the DER-encoded leaf certificate.

- `version: str`
- `server_name: str`
- `cipher: str`
- `peer_sha256: str`

### TraceOptions

[`pub struct TraceOptions`](../lib/jetstream/options.blood#L6)

Select which direct API calls reach the current ClientTrace layer. Each snapshot owns its own selection. Handlers remain scoped effects.

- `request_sent: bool = true`
- `response_received: bool = true`
- `request_failed: bool = true`

### UserProof

[`pub struct UserProof`](../lib/security/nkey.blood#L5)

The CONNECT proof contains a public NKey or a JWT and a signature over the broker's nonce. No private key material is sent over the wire.

- `public_key: str = ""`
- `jwt: str = ""`
- `signature: str`

### WatchOptions

[`pub struct WatchOptions`](../lib/kv/watch.blood#L4) · [Methods](api.md#watchoptions)

- `include_history: bool = false`
- `updates_only: bool = false`
- `ignore_deletes: bool = false`
- `meta_only: bool = false`
- `resume_from_revision: u64 = 0`

### WebSocketOptions

[`pub struct WebSocketOptions`](../lib/websocket/upgrade.blood#L3)

- `proxy_path: str = ""` — Override the URL path for the HTTP upgrade. Omit the query and fragment.
- `headers: Headers = Headers {}` — Additional HTTP headers. Reserved upgrade and framing headers are rejected.
- `header_provider: str = ""` — Reload headers on each upgrade via WebSocketHeaders. Leave headers empty.
- `compression: bool = false` — Offer permessage-deflate without context takeover in either direction.

## Enums

[AckAction](#ackaction) · [AckPolicy](#ackpolicy) · [ApiRoute](#apiroute) · [Compression](#compression) · [ConnectOption](#connectoption) · [DeliverPolicy](#deliverpolicy) · [DiscardPolicy](#discardpolicy) · [EncodedCallback](#encodedcallback) · [Encoding](#encoding) · [ErrorKind](#errorkind) · [EventKind](#eventkind) · [FetchLimit](#fetchlimit) · [Flow](#flow) · [GobShape](#gobshape) · [GobValue](#gobvalue) · [Identity](#identity) · [KeyUpdate](#keyupdate) · [KeyValueOp](#keyvalueop) · [LoginValue](#loginvalue) · [ObjectUpdate](#objectupdate) · [PersistMode](#persistmode) · [PrefetchMode](#prefetchmode) · [PriorityPolicy](#prioritypolicy) · [ProtoValue](#protovalue) · [Provider](#provider) · [ReplayPolicy](#replaypolicy) · [RequestContext](#requestcontext) · [RetentionPolicy](#retentionpolicy) · [RetryDecision](#retrydecision) · [ServiceVerb](#serviceverb) · [Status](#status) · [Storage](#storage) · [SubscriptionOption](#subscriptionoption) · [SubscriptionStatus](#subscriptionstatus) · [SubscriptionType](#subscriptiontype)

### AckAction

[`pub enum AckAction`](../lib/jetstream/ack_options.blood#L13)

- `Ack`
- `Nak`
- `NakAfterNs(u64)`
- `Term`
- `TermWithReason(str)`
- `Progress`

### AckPolicy

[`pub enum AckPolicy`](../lib/jetstream/consumer_config.blood#L9)

- `Explicit`
- `All`
- `None`
- `FlowControl`

### ApiRoute

[`pub enum ApiRoute`](../lib/jetstream/options.blood#L30)

- `Default`
- `Domain`
- `Prefix`

### Compression

[`pub enum Compression`](../lib/jetstream/stream_config.blood#L17)

- `None`
- `S2`

### ConnectOption

[`pub enum ConnectOption`](../lib/core/settings.blood#L6)

Optional settings applied in order. This lets a caller combine defaults with configuration supplied by separate services. None leaves the current setting alone. All changes are committed together after validation.

- `Primary(str)`
- `Provider(Provider)`
- `Name(str)`
- `ReconnectBuffer(u64)`
- `Timeout(i64)`
- `NoCallbacksAfterClientClose`
- `Dialer(TcpDialer)`
- `Multipath(bool)`
- `Heartbeat { interval_ms: u64, max_outstanding: i64 }`
- `Secure(std.Vec<TlsOptions>)`

### DeliverPolicy

[`pub enum DeliverPolicy`](../lib/jetstream/consumer_config.blood#L5)

- `All`
- `Last`
- `New`
- `ByStartSequence`
- `ByStartTime`
- `LastPerSubject`

### DiscardPolicy

[`pub enum DiscardPolicy`](../lib/jetstream/stream_config.blood#L13)

- `Old`
- `New`

### EncodedCallback

[`pub enum EncodedCallback<T>`](../lib/codec/callback.blood#L7)

Function pointers for a registry of dynamically selected handlers. Notifications accept no data and cannot handle a NATS delivery. Use EncodedClient.listen for closures with captures, effects or failures.

- `Notify(fn() -> Flow)`
- `Raw(fn(Message) -> Flow)`
- `Payload(fn(T) -> Flow)`
- `Subject(fn(str, T) -> Flow)`
- `Reply(fn(str, str, T) -> Flow)`

### Encoding

[`pub enum Encoding`](../lib/codec/encoding.blood#L6) · [Methods](api.md#encoding)

Select an encoder at the boundary of a configuration-driven application. Use publish_json or ordinary byte sends when the format is fixed.

- `Default`
- `Json`
- `Protobuf`
- `Gob`

### ErrorKind

[`pub enum ErrorKind`](../lib/core/error.blood#L5)

Stable categories for handling failures without parsing server text.

- `Protocol` — The peer supplied malformed data or an unexpected protocol response.
- `Invalid` — The caller supplied an invalid option, argument or handle.
- `Busy` — A local queue, byte budget or operation limit is full. Reduce concurrency before retrying.
- `Timeout` — An operation timed out. A write or request may already have reached the server.
- `NoResponders` — No responder was available for a request. Check service availability and routing.
- `Disconnected` — The session is offline or was interrupted. Check the connection and recovery policy.
- `Closed` — The handle or operation is closed. Further work may need a fresh handle.
- `Authentication` — The server rejected credentials. Check the identity and any rotation in progress.
- `Permission` — An authenticated operation was denied. Check subject or account permissions.
- `Tls` — The TLS setup, handshake, certificate verification or encrypted transport failed.
- `Server` — A server error that has no more specific category. Inspect the diagnostic.
- `SlowConsumer` — A bounded delivery queue lost work. Inspect drop counters and reconcile missing data.
- `StaleConnection` — The peer stopped answering heartbeat probes or reported a stale connection.
- `NoSubscription` — The subscription ID is missing, retired or invalid for this operation.
- `MaxPayload` — The message, headers or input exceed a size limit.
- `MaxConnections` — The broker or account connection limit was reached.
- `MaxSubscriptions` — The broker's subscription limit was reached.
- `Unsupported` — The operation requires a capability unavailable in the current configuration.
- `JetStream` — A JetStream operation failed. Inspect code and err_code when supplied.
- `NotFound` — The requested resource or record was not found.
- `Conflict` — A revision, configuration, ownership or other precondition did not match. Read the current state.
- `Deleted` — The resource was removed or its last entry is a tombstone.
- `DigestMismatch` — The object or backup failed its length, chunk count or digest check. Discard the result.
- `Cancelled` — The caller or driver was cancelled. An operation in flight may still have taken effect.
- `ReconnectBuffer` — The offline publication buffer cannot admit the next frame or batch.
- `AlreadyAcked` — A final acknowledgment was already issued on this message.
- `MissedHeartbeat` — A JetStream consumer missed a heartbeat. Check consumer and stream progress.
- `SequenceMismatch` — A sequence check failed. Resume from a confirmed cursor if the data is still available.
- `Decode` — The codec could not interpret the value using the expected schema.
- `Service` — The service returned an application error or could not produce a response.
- `DeadlineExceeded` — The request context's deadline elapsed. A new attempt needs a live context.

### EventKind

[`pub enum EventKind`](../lib/client.blood#L7)

- `Connected`
- `Disconnected`
- `Reconnecting`
- `Reconnected`
- `ReconnectFailed`
- `LameDuck`
- `Discovered`
- `SlowConsumer`
- `ServerError`
- `Draining`
- `Drained`
- `Closed`
- `SubscriptionActive`
- `SubscriptionDraining`
- `SubscriptionClosed`

### FetchLimit

[`pub enum FetchLimit`](../lib/jetstream/deadlines.blood#L47)

Signed sizes allow validation before converting external input to the unsigned wire representation. One and Bytes cannot take a second cap.

- `Messages(i64)`
- `Bytes(i64)`
- `One`

### Flow

[`pub enum Flow`](../lib/core/listen.blood#L6)

Returned by a message callback. Drain keeps deliveries queued before the server's unsubscribe barrier. Stop discards any pending deliveries.

- `Continue`
- `Drain`
- `Stop`

### GobShape

[`pub enum GobShape`](../lib/codec/gob/types.blood#L24)

- `Array { element: u64, length: u64 }`
- `Slice(u64)`
- `Struct(std.Vec<GobField>)`
- `Map { key: u64, element: u64 }`

### GobValue

[`pub enum GobValue`](../lib/codec/gob/types.blood#L35) · [Methods](api.md#gobvalue)

Each struct contains just its present fields, in ascending schema order. The caller controls map ordering and omission of zero-valued fields.

- `Bool(bool)`
- `Int(i64)`
- `Uint(u64)`
- `Float(f64)`
- `Bytes(std.bytes.Bytes)`
- `String(str)`
- `List(std.Vec<nats.GobValue>)`
- `Struct(std.Vec<GobMember>)`
- `Map(std.Vec<GobPair>)`

### Identity

[`pub enum Identity`](../lib/security/credentials.blood#L5)

Files are reopened on every handshake so a reconnect can pick up rotated credentials. External names are interpreted by an application Signer.

- `None`
- `SeedFile(str)`
- `Credentials(str)`
- `Files { jwt: str, seed: str }`
- `External(str)`
- `TokenFile(str)`
- `Login(str)`
- `Memory`

### KeyUpdate

[`pub enum KeyUpdate`](../lib/kv/watch.blood#L27)

- `Entry { entry: KeyValueEntry }`
- `Ready`

### KeyValueOp

[`pub enum KeyValueOp`](../lib/kv/entry.blood#L4)

- `Put`
- `Delete`
- `Purge`

### LoginValue

[`pub enum LoginValue`](../lib/security/login.blood#L5)

Supply the username/password or token for the current endpoint. The URL passed to a layer contains only scheme, host and port.

- `User { name: str, password: str }`
- `Token(str)`

### ObjectUpdate

[`pub enum ObjectUpdate`](../lib/object/watch.blood#L3)

- `Entry { info: ObjectInfo }`
- `Ready`

### PersistMode

[`pub enum PersistMode`](../lib/jetstream/stream_config.blood#L21)

- `Default`
- `Async`

### PrefetchMode

[`pub enum PrefetchMode`](../lib/jetstream/messages.blood#L6)

Batch reserves a second batch at the threshold. Window refills only the used part of the original allowance once below the threshold.

- `Batch`
- `Window`

### PriorityPolicy

[`pub enum PriorityPolicy`](../lib/jetstream/consumer_config.blood#L17)

- `PinnedClient`
- `Overflow`
- `Prioritized`

### ProtoValue

[`pub enum ProtoValue`](../lib/codec/protobuf.blood#L8) · [Methods](api.md#protovalue)

- `Varint(u64)`
- `Fixed64(u64)`
- `Bytes(std.bytes.Bytes)`
- `Fixed32(u32)`

### Provider

[`pub enum Provider`](../lib/core/provider.blood#L7)

Keys select a provider in the application's TransportProvider layer. A local connection ignores the URL for dialing. The URL still supplies protocol options and the TLS server identity.

- `InProcess(str)`
- `Custom(str)`

### ReplayPolicy

[`pub enum ReplayPolicy`](../lib/jetstream/consumer_config.blood#L13)

- `Instant`
- `Original`

### RequestContext

[`pub enum RequestContext`](../lib/core/context.blood#L6) · [Methods](api.md#requestcontext)

Absolute monotonic deadline in nanoseconds. Scoped work also observes cancellation of its enclosing Blood task. Background has no deadline.

- `Background`
- `Scoped`
- `Until(u64)`

### RetentionPolicy

[`pub enum RetentionPolicy`](../lib/jetstream/stream_config.blood#L9)

- `Limits`
- `Interest`
- `WorkQueue`

### RetryDecision

[`pub enum RetryDecision`](../lib/jetstream/backoff.blood#L17)

Return Retry to retain the most recent failure for exhaustion. Return Complete on success or fail the callback to stop with a terminal error.

- `Complete`
- `Retry(Error)`

### ServiceVerb

[`pub enum ServiceVerb`](../lib/service/types.blood#L4) · [Methods](api.md#serviceverb)

- `Ping`
- `Info`
- `Stats`

### Status

[`pub enum Status`](../lib/client.blood#L4)

- `Connected`
- `Disconnected`
- `Reconnecting`
- `Draining`
- `Closed`

### Storage

[`pub enum Storage`](../lib/jetstream/stream_config.blood#L5)

- `File`
- `Memory`

### SubscriptionOption

[`pub enum SubscriptionOption`](../lib/jetstream/subscription_plan.blood#L5)

Subscription options for configuration assembled at runtime. Durations other than heartbeat are in nanoseconds, like ConsumerConfig.

- `Stream(str)`
- `Bind(Consumer)`
- `Durable(str)`
- `Name(str)`
- `Subject(str)`
- `DeliverySubject(str)`
- `Queue(str)`
- `Description(str)`
- `Delivery(DeliverPolicy)`
- `StartSequence(u64)`
- `StartTime(str)`
- `Replay(ReplayPolicy)`
- `Ack(AckPolicy)`
- `AckWait(u64)`
- `ManualAck`
- `MaxDeliver(i64)`
- `MaxWaiting(i64)`
- `MaxAckPending(i64)`
- `RateLimit(u64)`
- `InactiveThreshold(i64)`
- `HeartbeatMs(u64)`
- `FlowControl`
- `HeadersOnly`

### SubscriptionStatus

[`pub enum SubscriptionStatus`](../lib/core/events.blood#L24)

- `Active`
- `SlowConsumer`
- `Draining`
- `Closed`

### SubscriptionType

[`pub enum SubscriptionType`](../lib/core/subscribe.blood#L13)

- `Sync`
- `Callback`
- `Channel`

## Services

[ClientTrace](#clienttrace) · [ConnectionInfo](#connectioninfo) · [Dialer](#dialer) · [EndpointHandler](#endpointhandler) · [Inboxes](#inboxes) · [JetStreamManager](#jetstreammanager) · [JetStreamMessaging](#jetstreammessaging) · [Login](#login) · [MessageFilter](#messagefilter) · [Messaging](#messaging) · [Pulls](#pulls) · [PushEvents](#pushevents) · [PushHandler](#pushhandler) · [ReconnectPolicy](#reconnectpolicy) · [ServiceHooks](#servicehooks) · [Signer](#signer) · [TlsCredentials](#tlscredentials) · [TransportProvider](#transportprovider) · [WebSocketHeaders](#websocketheaders)

### ClientTrace

[`pub shareable service ClientTrace default ClientTrace.Disabled`](../lib/jetstream/trace.blood#L5)

Hooks for JetStream API traffic. Payloads can contain stored application data. Handlers choose which, if any, fields to record. No logging by default.

- `fn request_sent(subject: str, payload: [u8])`
- `fn response_received(subject: str, payload: [u8], headers: Headers)`
- `fn request_failed(subject: str, error: Error)`

### ConnectionInfo

[`pub shareable service ConnectionInfo`](../lib/shared/requester.blood#L50)

- `fn snapshot() -> ConnectionState fails { Error }`

### Dialer

[`pub shareable service Dialer default Dialer.Tcp`](../lib/core/dialer.blood#L54)

Provide a layer to replace address resolution or the TCP connection step. Use the absolute monotonic deadline for every attempt. TLS and WebSocket negotiation still use the original server's identity.

- `fn connect(host: str, port: u16, deadline_ns: u64) -> Dialed fails { Error }`
- `fn routes(_host: str, _port: u16, _deadline_ns: u64, _requested: Option<bool>) -> Option<TcpRoutes> fails { Error }` — Return resolved addresses to delegate TCP setup to the client. None selects configured(), which by default calls connect(). Default implementation available.
- `fn configured(host: str, port: u16, deadline_ns: u64, _policy: TcpDialer, _multipath: Option<bool>) -> Dialed fails { Error }` — Default implementation available.

### EndpointHandler

[`pub service EndpointHandler`](../lib/service/request.blood#L49)

Supply a layer at the service boundary. A handler can use its own declared dependencies without giving business logic access to the socket.

- `fn handle(req: ServiceRequest) -> ServiceReply fails { Error }`

### Inboxes

[`pub shareable service Inboxes`](../lib/shared/requester.blood#L56)

Protocol-specific subscriptions. Unsolicited deliveries stay out of the ordinary "next available" stream on the same connection.

- `fn owns(box: DeliveryInbox) -> bool` — Test whether the current provider can operate on this inbox. Custom detached inboxes are scoped to the application's own layer. Default implementation available.
- `fn new_subject() -> str fails { Error }`
- `fn gather(subject: str, headers: Headers, data: [u8], limit: u64, deadline_ns: u64) -> DeliveryInbox fails { Error }`
- `fn window(base: str, limit: u64) -> DeliveryInbox fails { Error }`
- `fn fast_window(base: str, limit: u64) -> DeliveryInbox fails { Error }`
- `fn send_on(box: DeliveryInbox, subject: str, reply: str, headers: Headers, data: [u8]) fails { Error }`
- `fn send_batch_on(box: DeliveryInbox, move messages: Vec<Message>) fails { Error }`
- `fn listen(subject: str, queue: str) -> DeliveryInbox fails { Error }`
- `fn push_inbox(subject: str, queue: str, limit: u64) -> DeliveryInbox fails { Error }`
- `fn push_stats(box: DeliveryInbox) -> SubscriptionStats fails { Error }`
- `fn next_before(box: DeliveryInbox, deadline_ns: u64) -> Message fails { Error }`
- `fn next_batch_before(box: DeliveryInbox, limit: u64, deadline_ns: u64) -> Vec<Message> fails { Error }`
- `fn drain(box: DeliveryInbox) fails { Error }`
- `fn release(box: DeliveryInbox)`

### JetStreamManager

[`pub service JetStreamManager`](../lib/jetstream/access.blood#L19)

Stream and consumer administration without publication methods. Accept optional configurations from settings loaders and reject missing input before contacting the broker.

- `fn create_stream(mut c: Client, config: Option<StreamConfig>) -> StreamInfo fails { Error }`
- `fn update_stream(mut c: Client, config: Option<StreamConfig>) -> StreamInfo fails { Error }`
- `fn stream_info(mut c: Client, stream: str) -> StreamInfo fails { Error }`
- `fn list_streams(mut c: Client, filter: str) -> Vec<StreamInfo> fails { Error }`
- `fn delete_stream(mut c: Client, stream: str) fails { Error }`
- `fn add_consumer(mut c: Client, stream: str, config: Option<ConsumerConfig>) -> ConsumerInfo fails { Error }`
- `fn update_consumer(mut c: Client, stream: str, config: Option<ConsumerConfig>) -> ConsumerInfo fails { Error }`
- `fn consumer_info(mut c: Client, key: Consumer) -> ConsumerInfo fails { Error }`
- `fn list_consumers(mut c: Client, stream: str) -> Vec<ConsumerInfo> fails { Error }`
- `fn delete_consumer(mut c: Client, key: Consumer) fails { Error }`

### JetStreamMessaging

[`pub service JetStreamMessaging`](../lib/jetstream/access.blood#L6)

Message operations for a worker that only publishes or subscribes. The layer owns the JetStream options. The caller lends the connection for each operation and needs no ambient network capabilities.

- `fn publish(mut c: Client, subject: str, data: [u8]) -> PubAck fails { Error }`
- `fn publish_msg(mut c: Client, message: Message) -> PubAck fails { Error }`
- `fn push(mut c: Client, plan: SubscriptionPlan) -> PushSubscription fails { Error }`
- `fn next(mut c: Client, mut sub: PushSubscription, timeout_ms: u64) -> Message fails { Error }`
- `fn pull(mut c: Client, plan: SubscriptionPlan) -> PullConsumer fails { Error }`
- `fn fetch(mut c: Client, mut consumer: PullConsumer, options: FetchOptions) -> MessageBatch fails { Error }`
- `fn ack(mut c: Client, mut message: Message) fails { Error }`

### Login

[`pub shareable service Login default Login.Files`](../lib/security/login.blood#L10)

- `fn read(identity: Identity, url: str) -> LoginValue fails { Error }`

### MessageFilter

[`pub shareable service MessageFilter default MessageFilter.Allow`](../lib/core/pump.blood#L7)

An opt-in receive hook for one exact subject. It sees a borrowed message after wire statistics, before flow control, pending queues or delivery. The reader calls it synchronously. Keep it fast and never block on the same connection. Dropping ordered data can trigger gap recovery.

- `fn accept(message: Message) -> bool`

### Messaging

[`pub shareable service Messaging`](../lib/shared/requester.blood#L5)

Application code can depend on this small service instead of holding a client. Install Messaging.Shared(bus) in each application scope.

- `fn publish(subject: str, reply: str, headers: Headers, data: [u8]) fails { Error }`
- `fn post(subject: str, data: [u8]) fails { Error }` — Submit bytes without waiting for an I/O turn. A synchronous layer can use the default implementation. Flush to order later operations. Default implementation available.
- `fn request(subject: str, headers: Headers, data: [u8], timeout_ms: u64) -> Message fails { Error }`
- `fn request_until(subject: str, headers: Headers, data: [u8], _deadline_ns: u64, remaining_ms: u64) -> Message fails { Error }` — The shared driver uses the absolute cutoff. Layers implementing only millisecond requests get the remaining budget rounded up. Default implementation available.
- `fn flush(timeout_ms: u64) fails { Error }`

### Pulls

[`pub shareable service Pulls`](../lib/shared/requester.blood#L22)

- `fn await_connection(deadline_ns: u64) fails { Error }`
- `fn fetch(js: JetStream, key: Consumer, options: FetchOptions) -> MessageBatch fails { Error }`
- `fn start_pull(js: JetStream, key: Consumer, options: FetchOptions) -> SharedFetch fails { Error }`
- `fn start_priority(js: JetStream, key: Consumer, options: FetchOptions, _limit: u64) -> SharedFetch fails { Error }` — A shared driver may replenish count-limited priority pulls in place. Other providers can use the two-inbox implementation. Default implementation available.
- `fn start_pull_before(js: JetStream, key: Consumer, options: FetchOptions, priority_limit: Option<u64>, _submit_by: u64) -> SharedFetch fails { Error }` — Limit how long the caller can wait to start a pull. Accepted requests keep their independent delivery deadline. The default delegates to the provider's ordinary or priority pull operation. Default implementation available.
- `fn read_pull(box: DeliveryInbox, deadline_ns: u64) -> Message fails { Error }`
- `fn read_pair(first: DeliveryInbox, _second: DeliveryInbox, deadline_ns: u64) -> Message fails { Error }` — Select the earliest pending delivery when a priority group can interleave two pulls. Serial providers can read the first to the end. Default implementation available.
- `fn pending_pull(box: DeliveryInbox) -> u64 fails { Error }`
- `fn drain_pull(box: DeliveryInbox, second: Option<DeliveryInbox>) fails { Error }`
- `fn release_pull(box: DeliveryInbox)`

### PushEvents

[`pub shareable service PushEvents`](../lib/shared/ordered_receiver.blood#L56)

Report failures from an independent subscription task to its driver.

- `fn report(sid: u64, error: Error)`

### PushHandler

[`pub shareable service PushHandler default PushHandler.Missing`](../lib/shared/push_handler.blood#L6)

Install one handler for the scope of serve_shared. Layers can carry service dependencies and state without exposing a connection to callers. A missing handler is rejected before opening a delivery subscription.

- `fn installed() -> bool`
- `fn handle(mut message: Message) -> Flow fails { Error }`

### ReconnectPolicy

[`pub shareable service ReconnectPolicy default ReconnectPolicy.Rotate`](../lib/core/reconnect_policy.blood#L13)

Override this service to select a preferred server, change the delay between dials or stop recovery by returning an error.

- `fn choose(servers: Vec<Server>, previous: ServerInfo, attempt: u64, suggested: ReconnectChoice) -> ReconnectChoice fails { Error }`

### ServiceHooks

[`pub shareable service ServiceHooks default ServiceHooks.Disabled`](../lib/service/hooks.blood#L6)

Hooks run in the task serving this instance, outside the shared driver. stats_data may supply fresh data for a STATS query or keep the value provided by set_stats_data. stopped runs once even on deferred release.

- `fn stats_data(service: MicroService, endpoint: EndpointStats) -> Option<std.json.Value>`
- `fn failed(service: MicroService, subject: str, error: Error)`
- `fn stopped(service: MicroService)`

### Signer

[`pub shareable service Signer default Signer.Files`](../lib/security/credentials.blood#L16)

- `fn sign(identity: Identity, nonce: str) -> UserProof fails { Error }`

### TlsCredentials

[`pub shareable service TlsCredentials default TlsCredentials.Files`](../lib/security/tls_credentials.blood#L12)

- `fn load(options: TlsOptions, server_name: str, mut output: TlsMaterial) fails { Error }`

### TransportProvider

[`pub shareable service TransportProvider default TransportProvider.Missing`](../lib/core/provider.blood#L26)

- `fn open(request: DialRequest) -> ProvidedTransport fails { Error }`

### WebSocketHeaders

[`pub shareable service WebSocketHeaders default WebSocketHeaders.Disabled`](../lib/websocket/upgrade.blood#L16)

Called separately for every HTTP upgrade, including reconnects. The server argument contains the scheme and authority without credentials.

- `fn get(provider: str, server: str) -> Headers fails { Error }`

## Traits

[BucketStatus](#bucketstatus) · [ObjectLinkTarget](#objectlinktarget) · [WireValue](#wirevalue)

### BucketStatus

[`pub trait BucketStatus`](../lib/jetstream/stores.blood#L41)

Convert the backing stream to its Key Value or Object Store status.

- `fn from_stream(move info: StreamInfo) -> Self`

### ObjectLinkTarget

[`pub trait ObjectLinkTarget`](../lib/object/links.blood#L6)

A resolved object reference, or a bucket reference for directory links. Accept borrowed optional handles so a failed lookup cannot accidentally create an empty link.

- `fn reference(target: Option<view Self>) -> ObjectLink fails { Error }`

### WireValue

[`pub trait WireValue`](../lib/codec/encoding.blood#L20)

Implement for application types with their own wire schema. Errors returned by encode are synchronous and never touch the connection.

- `fn encode(value: Self, codec: Encoding) -> std.bytes.Bytes fails { Error }`
- `fn decode(data: [u8], codec: Encoding) -> Self fails { Error }`

## Capability bundles

[Network](#network) · [Signing](#signing)

### Network

[`pub bundle Network`](../lib/core/options.blood#L8)

Capabilities required by the network client. No global singleton or implicit environment lookup. The CLI translates its environment to Options.

- `std.sys.Net.Live`
- `std.sys.SystemFs`
- `std.sys.TlsRoots.Live`
- `Native`
- `Signer.Files`
- `TlsCredentials.Files`
- `Login.Files`
- `ReconnectPolicy.Rotate`
- `DirectAttempt`
- `Dialer.Tcp`
- `TransportProvider.Missing`
- `ClientTrace.Disabled`
- `MessageFilter.Allow`
- `ServiceHooks.Disabled`
- `WebSocketHeaders.Disabled`
- `std.sys.Poll.Live`
- `std.sys.Clock.Live`
- `std.sys.Dns.Live`
- `std.sys.Random.Live`

### Signing

[`pub bundle Signing`](../lib/core/options.blood#L4)

The native capability needed by a custom signer using sign_user_seed.

- `Native`

## Constants

[DEFAULT_CHUNK_SIZE](#default_chunk_size) · [DEFAULT_URL](#default_url) · [GOB_BOOL](#gob_bool) · [GOB_BYTES](#gob_bytes) · [GOB_FLOAT](#gob_float) · [GOB_INT](#gob_int) · [GOB_STRING](#gob_string) · [GOB_UINT](#gob_uint) · [MAX_DATA](#max_data) · [MAX_HISTORY](#max_history) · [MAX_SHARED_BATCH](#max_shared_batch) · [VERSION](#version)

### DEFAULT_CHUNK_SIZE

[`pub const DEFAULT_CHUNK_SIZE: u64`](../lib/object/store.blood#L3)

- `DEFAULT_CHUNK_SIZE: u64 = 131072`

### DEFAULT_URL

[`pub const DEFAULT_URL: str`](../lib/core/options.blood#L30)

- `DEFAULT_URL: str = "nats://127.0.0.1:4222"`

### GOB_BOOL

[`pub const GOB_BOOL: u64`](../lib/codec/gob/types.blood#L5)

Primitive IDs from Go's encoding/gob. Application IDs start at 64. Each NATS payload is a self-contained stream with one top-level value.

- `GOB_BOOL: u64 = 1`

### GOB_BYTES

[`pub const GOB_BYTES: u64`](../lib/codec/gob/types.blood#L9)

- `GOB_BYTES: u64 = 5`

### GOB_FLOAT

[`pub const GOB_FLOAT: u64`](../lib/codec/gob/types.blood#L8)

- `GOB_FLOAT: u64 = 4`

### GOB_INT

[`pub const GOB_INT: u64`](../lib/codec/gob/types.blood#L6)

- `GOB_INT: u64 = 2`

### GOB_STRING

[`pub const GOB_STRING: u64`](../lib/codec/gob/types.blood#L10)

- `GOB_STRING: u64 = 6`

### GOB_UINT

[`pub const GOB_UINT: u64`](../lib/codec/gob/types.blood#L7)

- `GOB_UINT: u64 = 3`

### MAX_DATA

[`pub const MAX_DATA: u64`](../lib/core/protocol.blood#L57)

- `MAX_DATA: u64 = 67108864`

### MAX_HISTORY

[`pub const MAX_HISTORY: u64`](../lib/kv/bucket.blood#L3)

- `MAX_HISTORY: u64 = 64`

### MAX_SHARED_BATCH

[`pub const MAX_SHARED_BATCH: u64`](../lib/shared/batch.blood#L4)

Limit work in a single driver command so reads and timers keep moving.

- `MAX_SHARED_BATCH: u64 = 1024`

### VERSION

[`pub const VERSION: str`](../lib/core/options.blood#L31)

- `VERSION: str = "0.2.0"`
