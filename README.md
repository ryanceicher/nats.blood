# NATS for Blood

An independent [NATS](https://nats.io) client for Blood. Publish and subscribe, serve requests, or use JetStream for durable delivery, Key Value and Object Store.

**Experimental** · [0.2.0](CHANGELOG.md) · Blood 0.0.28 · Linux x86-64 · [Windows x64](docs/windows.md) · [Apache-2.0](LICENSE)

[Install](#add-the-client-to-an-application) · [Docs](docs/README.md) · [Examples](examples/README.md) · [API reference](docs/api.md) · [Compatibility](docs/parity.md) · [Support](CONTRIBUTING.md#support)

## Publish and subscribe

The [`nats` package](lib/README.md) manages the connection inside `with_client`. This program subscribes to a fresh subject, sends one message and waits up to one second for it.

```blood
namespace hello

pub fn main() needs { std.sys.Env, std.sys.Stdio } fails { nats.Error, std.sys.IoError } {
    provide { nats.Network, std.tasks.PoolTasks } {
        let address = std.sys.Env.var("NATS_ADDR") ?? nats.DEFAULT_URL
        let text = nats.with_client(nats.Options { servers: [address] }) { client =>
            let subject = nats.inbox(mut client)
            let sid = nats.subscribe(mut client, subject)?
            nats.publish(mut client, subject, "Hello from Blood!")?
            let message = nats.next_for(mut client, sid, 1000)?
            message.text()?
        }?
        std.sys.Stdio.write_out("$text\n")?
    }
}
```

## Add the client to an application

Install [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28), Clang and [C development headers](dependencies.md#for-applications). The library lives in [`lib/`](lib/README.md). Blood fetches a pinned [AWS-LC archive](https://github.com/anomalyco/awslc/releases/tag/v5.19.0-1) for TLS and NKey signing. You can use the library independently of the CLI and Go test tools.

Upgrading from an earlier build? Read the [0.0.28 trust and offline build changes](docs/README.md#upgrading-from-blood-0027). Applications on [0.0.26](docs/README.md#upgrading-from-blood-0026) or [0.0.21](docs/README.md#upgrading-from-blood-0021) should also check transitive grants and typed listeners.

Review the [native code and permissions](lib/README.md). Set `NATS_REPO` to this repository’s Git URL and `NATS_REV` to a full commit ID, or [get both from your local clone](docs/README.md#install-from-a-local-checkout). Outside the client checkout, run

```sh
blood new hello
cd hello
blood toolchain use 0.0.28
blood pkg add "$NATS_REPO" --rev "$NATS_REV" --path lib --name nats \
  --allow-ffi --caps Clock,Env,Fs,Net,Random,Scheduler
blood pkg lock
blood pkg fetch
```

Replace `main.blood` with the [program above](#publish-and-subscribe). With a development server at `127.0.0.1:4222`, run `blood run`. You should see `Hello from Blood!`. Set `NATS_ADDR` to use another server. Commit `package.blood` and `package.lock` with your app.

**Trying it from a checkout?** Run `make examples` to try all ten examples against a temporary server. A [starter archive](docs/starter.md) also includes the library, examples and API reference.

## Choose an example

| I want to… | Start here |
| --- | --- |
| Publish and receive messages | [Core](examples/core.blood) · [Queue groups](examples/queue.blood) |
| Share one connection across tasks | [JSON request/reply](examples/request.blood) · [Reconnect](examples/recovery.blood) |
| Store and acknowledge orders | [JetStream](examples/jetstream.blood) · [Bounded publisher](examples/publisher.blood) |
| Handle redelivery and store results | [Worker](examples/worker.blood) · [KV and Object Store](examples/stores.blood) |
| Monitor queue pressure | [Metrics](examples/metrics.blood) |
| Bind a service to a request | [Blood service scopes](examples/services.blood) |

Use `with_client` when one task drives the connection. Use `with_shared` for background heartbeats, idle subscriptions and concurrent callers. See the [client guide](docs/client.md) for lifetimes, retries and backpressure. For NATS service discovery and endpoints, see the [microservices API](docs/api.md#microservice).

## Compatibility

The [ported nats.go v1.56.0 suite](docs/conformance.md) records 808 full passes among 810 active tests. Two ports are partial because this client always verifies TLS certificates. Eight upstream skips are excluded. See [known differences](docs/parity.md#differences-and-remaining-risks) and [secure connections](docs/security.md).

This is a community project. Blood and its TLS bindings are pre-alpha and unaudited. Use this client for evaluation only. Linux x86-64 is the primary platform. [Linux ARM64](docs/testing.md#linux-arm64) and [Windows x64](docs/windows.md) are experimental. Read the [runtime notes](docs/testing.md#runtime-diagnostics) before a pilot.

## Build and verify

From a checkout, `make demo` runs a local round trip and `make test` checks the library, examples and Go interoperability. See [build prerequisites](docs/README.md#build-from-a-checkout), the [optional CLI](docs/cli.md), [local benchmarks](docs/benchmarks.md) and [contributor guide](CONTRIBUTING.md).

On Linux x86-64, `make windows` builds a Windows CLI and `make windows-test` runs it under Wine. You can also [cross-compile your application](docs/windows.md#cross-compile-a-blood-application) or [build on Windows](docs/windows.md#build-on-windows).

Maintained by [@ryanceicher](MAINTAINERS.md). See the [changelog](CHANGELOG.md), [code of conduct](CODE_OF_CONDUCT.md) and [upstream attributions](NOTICE). Please [report security issues privately](SECURITY.md).
