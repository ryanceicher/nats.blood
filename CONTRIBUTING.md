# Contributing to NATS for Blood

This independent client targets the behavior of [nats.go](https://github.com/nats-io/nats.go) with Blood's ownership and effect system. Bug reports, small reproductions, documentation and performance data are all useful. Please follow the [code of conduct](CODE_OF_CONDUCT.md). For vulnerabilities, use the [security policy](SECURITY.md).

## Support

Use this repository's issue tracker for reproducible bugs and feature requests about the Blood client. Check the [known differences](docs/parity.md#differences-and-remaining-risks) and [changelog](CHANGELOG.md) first. During the experimental series, the [maintainer](MAINTAINERS.md) targets fixes to `main`. There are no long-term support branches or guaranteed response times.

## Reproduce a problem

Include the revision, `blood --version`, OS and architecture, NATS Server version, transport and whether you use `Client` or `SharedClient`. A small program against a disposable server is ideal. Give the expected and actual outcome. For intermittent failures, include the number of attempts and failures. Remove secrets, identifying subjects and application payloads.

When proposing a feature, describe the application that needs it. Links to [NATS design decisions](https://github.com/nats-io/nats-architecture-and-design/tree/main/adr), server documentation or another client help clarify expected behavior. The [porting index](docs/porting.md) is a useful starting point for Go equivalents.

## Set up a checkout

Use Blood 0.0.28. The primary build runs on Linux x86-64. You can [build and test Windows x64](docs/windows.md) on Linux or Windows. Check the [dependencies for your task](dependencies.md#for-contributors) and [toolchain instructions](docs/testing.md#reproduce-ci). Run commands at the workspace root. Use `blood guide` to explore the language and [AGENTS.md](AGENTS.md) to orient a coding agent.

```sh
make help
make check
make demo
make test
```

The live tests create brokers on loopback and clean them up. Keep any manual experiments on separate test accounts. Several workloads create or delete streams. A development server for interactive use is available via `make server-js`.

### Local Git checks

Start a topic branch with `git switch -c <topic>`. In a trusted clone run `make install-hooks` with Python 3.11+ and [Git 2.38+](https://git-scm.com/docs/git-ls-files/2.38.0#_field_names). Rerun it once to upgrade the original project hooks. The [installer](tools/hooks.py) preserves custom hooks and global settings. Linked worktrees share these hooks. They check the staged tree before commits and merges, reject commits on `main` and reject pushes that update or delete `main`.

For custom hooks, guard the current branch, call `make repo-check` before committing and pass Git's pre-push input to `python3 -m tools.hooks --push`. [T3 Code](t3.json) requests worktree setup automatically. [Antigravity](.agents/hooks.json) also checks shell commands in trusted workspaces. These local checks are advisory for anyone who can change the checkout or its Git configuration.

Run `make repo-check` after staging to see what would fail. To keep a new file locally, unstage it with `git restore --staged -- PATH`. Put local measurements, handoff notes and generated reports in `dist/` or `bench/bin/`. Link each new public guide from [the documentation index](docs/README.md). The [source policy](tools/repo.py) allows regular text files up to 1 MiB. Propose a policy change with a focused test when adding a new source type or top-level area.

## Where to change things

Applications install [`nats` from `lib/`](lib/README.md). The [root package](package.blood) builds the optional development CLI. Keep command defaults, test fixtures and benchmarks outside the installable package.

| Area | Start here |
| --- | --- |
| Library and connection lifecycle | [Package](lib), [direct client](lib/client.blood), [shared driver](lib/shared/driver.blood) and [scope helpers](lib/scoped.blood) |
| Protocol behavior | [Core](lib/core), [WebSocket](lib/websocket), [JetStream](lib/jetstream), [KV](lib/kv), [Object Store](lib/object) and [services](lib/service) |
| Trust and native calls | [Credentials](lib/security), [native adapters](lib/native) and [capabilities](lib/README.md) |
| Executables | [CLI entry point](main.blood), [commands](cli) and [standalone examples](examples) |
| Verification | [Blood scenarios](integration), [Python fixtures](tests) and [upstream test ports](conformance) |
| Performance | [Harnesses and controls](bench) and [measurement protocol](docs/benchmarks.md) |
| Documentation and packaging | [Guide index](docs/README.md), [API generator](tools/api.py), [starter](tools/starter.py) and [release checks](docs/releasing.md) |

## Submit a change

Use the [work item](.github/ISSUE_TEMPLATE/work-item.yml) for a scoped task. In the [PR template](.github/pull_request_template.md), link the issue with `Closes #<number>` or `Fixes #<number>`. For a trivial change, explain the exception with `No issue:`. Include a populated `## Verification` section. Check a draft locally with `python3 tools/pr_gate.py < /path/to/body.md`. The [workflow](.github/workflows/pr-gate.yml) checks the description again on edits. Reviewers evaluate the actual proof.

1. Add a focused regression test. Use a nearby Blood test for a pure state change, a scripted peer for partial I/O or a disposable broker for service behavior. Try `blood test -k "part of the name"`. For one integration module, build with `make integration` then run `PYTHONPATH=tests python3 -m unittest -v test_core`.
2. Keep protocol logic in Blood. Separate application policy from the connection owner. Preserve one owner for every linear resource and test cleanup on typed errors and cancellation. Keep a deadline across retries and avoid retrying ambiguous writes. Review shared and direct paths together.
3. Document public behavior and limits, including units and ownership. Use `python3 tools/api.py --diff HEAD` to [review public changes](docs/releasing.md#review-public-declarations). Run `make api` to regenerate the reference after declarations or source locations change. Keep the [client guide](docs/client.md), [Go mapping](docs/porting.md) and examples in sync.
4. Run the relevant checks from [testing.md](docs/testing.md). For client changes, start with `make test docs-check`. Use the [tooling checks](docs/testing.md#python-and-go-tooling) for Python or Go changes. Add `make package-check` for dependency changes, `make conformance-regression` for protocol changes and the relevant sanitizer or benchmark for ownership and performance changes.
5. Describe the user-visible change, tests run and remaining risks in the pull request. Document any change in defaults or expected resource use. For a benchmark claim, include the workload, repetition count and both builds. Keep raw trials, profiles and generated reports under `bench/bin/` or `dist/`. Attach sanitized evidence to a review or release when useful.

The [upstream comparison](docs/conformance.md) uses two checked-in test snapshots for regression checks. Preserve test IDs, skipped and partial cases and the original assertions when changing the harness. Update the reference only from complete runs and review it separately from behavior changes.

This project is [Apache-2.0](LICENSE). Preserve applicable copyright and attribution notices when adapting upstream material.
