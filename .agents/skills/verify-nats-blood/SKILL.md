---
name: verify-nats-blood
description: Verify the NATS for Blood client and CLI on Linux against disposable local brokers. Use for before/after proof of Core messaging, JetStream stores, Go interop, TLS and error handling.
---

# Verify NATS for Blood

## Launch

Use a trusted Git checkout on Linux with the [contributor tools](../../../dependencies.md#for-contributors), Bash and OpenSSL. From its root run the builds in series. The CLI is short-lived. Each drive starts its own servers on ephemeral loopback ports with empty stores.

```sh
make build verify bench/bin/nats-server bench/bin/go-nats bench/bin/interop
export PYTHONPATH=.
tests/verify_client.py doctor
```

## Doctor

Run `tests/verify_client.py doctor` before driving and after any unexpected result. It checks the binaries and CLI version, then asks a fresh broker for its identity and JetStream capabilities using `nats info`. Success requires the address of this run's broker and JetStream enabled. The probe leaves no record. Rebuild after source changes.

## Drive

Pick a [feature](features/README.md). For a complete pass use the commands below. Each drive repeats the health check. Separate checkouts may run concurrently. Serialize builds and drives that share an executable.

```sh
tests/verify_client.py core
tests/verify_client.py stores
tests/verify_client.py interop
tests/verify_client.py access
```

## Evidence

Each drive prints its path under `dist/verification/<feature>-<unique>.json`. Read that file after the process exits. Match its command, revision, dirty flag, CLI digest, transcript and `ok` result to the run. Repeat the same command on the base and proposed revisions. Quote the observed difference in the PR. Keep raw records local and sanitize excerpts.

## Cleanup

The fixtures stop their own processes and remove temporary stores and keys on scope exit, including assertion failures. No persistent server or manual kill is needed. Confirm the exit status and reopen the named evidence file. A missing record or a skipped case is incomplete proof.

## Helpers

Run `PYTHONPATH=. tests/verify_client.py --help` for the [driver](../../../tests/verify_client.py). Add `--json` to any command for machine-readable output. The helper ignores inherited broker settings. Use the [Windows procedure](../../../docs/windows.md) for Windows coverage.
