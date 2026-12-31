# Client benchmarks

Run benchmarks from the repository root. Start with the [workloads and setup guide](../docs/benchmarks.md). The [Blood workloads](../cli/bench) run through the development CLI. Applications using [the library](../lib) need none of these programs.

| Task | Entry point |
| --- | --- |
| Compare with the official Rust client | [Paired runner](rust_compare.py) and [async-nats adapter](async-rust) |
| Compare Blood, Go, C and Rust | [Four-client suite](suite.py), [Go adapter](main.go) and [C adapter](native/baseline.c) |
| Compare two Blood builds or APIs | [Build comparison](compare.py) and [API variants](variants.py) |
| Generate a report locally | [Four-client matrix](matrix.py) or [Rust matrix](rust_matrix.py) |

The test suite shares the [loopback broker](run.py), [temporary certificates](certs.py) and [Go module](go.mod). Its [interoperability peer](interop) and [API checks](portcheck) use the same nats.go version. Routine tests do not build the Rust or C comparison clients.

Keep raw samples and rendered reports in `bench/bin/` or `dist/`. The `.html.in` files are templates for the offline reports.
