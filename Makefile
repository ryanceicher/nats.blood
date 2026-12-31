# Blood shares a workspace store between builds. Concurrent invocations can
# supersede each other, including when separate goals are passed to make -j.
.NOTPARALLEL:
.DEFAULT_GOAL := build
.DELETE_ON_ERROR:

BLOOD_RELEASE_FLAGS ?= --release --opt 3 --lto full
GO := $(if $(shell command -v mise),mise exec go@1.27.5 -- go,go)
GOFMT := $(patsubst go,gofmt,$(GO))
RUFF ?= ruff
SERVER := bench/bin/nats-server
ROLLING_VERSIONS := 2.12.15 2.14.11
ROLLING_SERVERS := $(foreach v,$(ROLLING_VERSIONS),bench/bin/compat/$(v)/nats-server) $(SERVER)
COMPAT_VERSIONS := 2.10.29 2.11.17 $(ROLLING_VERSIONS)
BASELINES := bench/bin/go-nats bench/bin/c-nats bench/bin/rust-nats
CNATS := bench/bin/nats.c-3.15.0
CNATS_SHA := aed133ecf121b0ec454c9d28d34edab41898f56a67dacce09a1a645e84c0edfe

.PHONY: help build check test demo cli-demo server server-js bench verify integration examples build-examples
help:
	@printf '%s\n' \
		'make build           Build the release CLI in ./nats' \
		'make demo            Publish and receive on a disposable server' \
		'make cli-demo        Run the CLI walkthrough on a disposable server' \
		'make examples        Run the example applications' \
		'make install-hooks   Enable local checks before commits, merges and pushes' \
		'make repo-check      Check the Git index for local files and nonportable paths' \
		'make check           Run local tests, type checks, lint and API checks' \
		'make test            Check the client, live servers, examples and Go interop' \
		'make windows         Cross-build the Windows x64 CLI on Linux x86-64' \
		'make windows-test    Run Windows clients and brokers under Wine' \
		'make package-check   Install the library in a fresh Git consumer' \
		'make starter-check   Build and test the starter archive' \
		'make source-dist     Stage source archives from the current Git commit' \
		'make release-check   Test both distributions in clean workspaces' \
		'make docs-check      Verify links, snippets, API and Go mapping' \
		'make tools-check     Lint Python tools and check Go formatting' \
		'make compat          Exercise the broker matrix and rolling upgrades' \
		'make rolling-check   Upgrade live three-node JetStream clusters' \
		'make rust-compare    Compare Blood and async-nats (pass ARGS="--output FILE")' \
		'                     Select RUST_PROFILE=stock (default), full-lto or release' \
		'make rust-matrix     Run the full comparison with a prior client (see docs/benchmarks.md)' \
		'make report          Render a local four-client matrix in bench/bin/matrix' \
		'make rust-report     Render a local Rust matrix in dist/rust-runs' \
		'make report-check    Test the report generators without running benchmarks' \
		'make suite-check     Test the Go, Rust and C benchmark tools' \
		'See docs/testing.md for conformance, sanitizers and pressure tests.'

build:
	blood build $(BLOOD_RELEASE_FLAGS) -o nats

.PHONY: repo-check install-hooks
repo-check:
	python3 -m tools.repo --base "$${REPO_BASE:-}"

install-hooks:
	python3 -m tools.hooks --install

.PHONY: windows windows-test
windows:
	python3 tools/windows.py $(ARGS)

windows-test:
	PATH="$$($(GO) env GOROOT)/bin:$$PATH" python3 tools/windows.py --test $(ARGS)

.PHONY: properties guards api api-check port-check docs-check native-check tools-check
api:
	python3 tools/api.py --write

api-check:
	python3 tools/api.py --check

.PHONY: source-dist release-check
source-dist:
	python3 -m tools.release

release-check:
	python3 -m tools.release --check

.PHONY: starter starter-check package-check
package-check: $(SERVER)
	PYTHONPATH=. python3 tests/downstream.py

starter: api-check
	python3 tools/starter.py

starter-check: api-check $(SERVER)
	python3 tools/starter.py --check

port-check: api-check
	cd bench && $(GO) run ./portcheck

docs-check: port-check
	python3 tools/docs.py

tools-check: report-check
	$(RUFF) check bench conformance tests tools
	@files="$$($(GOFMT) -l bench/*.go bench/interop bench/portcheck conformance/*.go conformance/peer conformance/vectors tests/authfixture)" || exit 1; \
	if [ -n "$$files" ]; then printf 'Run gofmt on\n%s\n' "$$files"; exit 1; fi
	python3 -W error tools/test_members.py
	python3 -W error -m unittest tools.test_repo tools.test_checks tools.test_pr_gate

native-check:
	blood pkg fetch
	include=$$(python3 tools/awslc.py) && \
		$(CC) -std=c11 -fsyntax-only -Wall -Wextra -Wpedantic -Werror -I"$$include" lib/native/*.c

SEEDS ?= 65536
properties:
	BLOOD_TEST_TIMEOUT_MS=180000 blood test -k "seeded wire" --engine native --release --seeds $(SEEDS)

guards:
	blood test --engine native --guard
	blood test --engine native --guard=underflow

$(SERVER):
	mkdir -p bench/bin
	GOBIN="$(CURDIR)/bench/bin" $(GO) install github.com/nats-io/nats-server/v2@v2.15.4

bench/bin/compat/%/nats-server:
	mkdir -p "$(@D)"
	GOBIN="$(abspath $(@D))" $(GO) install github.com/nats-io/nats-server/v2@v$*

.PHONY: compat-servers compat rolling-check
compat-servers: $(foreach v,$(COMPAT_VERSIONS),bench/bin/compat/$(v)/nats-server)

rolling-check: $(ROLLING_SERVERS) build verify
	PYTHONPATH=. python3 tests/rolling.py $(ROLLING_SERVERS)

compat: compat-servers rolling-check bench/bin/interop build-examples
	PYTHONPATH=. python3 tests/compatibility.py $(COMPAT_VERSIONS)

bench/bin/go-nats: $(wildcard bench/*.go) bench/go.mod bench/go.sum Makefile
	mkdir -p bench/bin
	cd bench && $(GO) build -buildvcs=false -o bin/go-nats .

$(CNATS)/CMakeLists.txt:
	mkdir -p $(CNATS)
	curl -fsSL --retry 3 https://codeload.github.com/nats-io/nats.c/tar.gz/refs/tags/v3.15.0 -o $(CNATS).tar.gz
	echo "$(CNATS_SHA)  $(CNATS).tar.gz" | sha256sum -c -
	tar -xzf $(CNATS).tar.gz -C $(CNATS) --strip-components=1

# The Object Store implementation uses OpenSSL for SHA-256 even over TCP.
$(CNATS)/build-tls/lib/libnats_static.a: $(CNATS)/CMakeLists.txt
	cmake -S $(CNATS) -B $(CNATS)/build-tls -DCMAKE_BUILD_TYPE=Release \
		-DNATS_BUILD_WITH_TLS=ON -DNATS_BUILD_EXAMPLES=OFF -DNATS_BUILD_LIB_SHARED=OFF -DBUILD_TESTING=OFF
	cmake --build $(CNATS)/build-tls --target nats_static --parallel 4

bench/bin/c-nats: bench/native/baseline.c bench/native/parallel.c bench/native/jetstream.c bench/native/stores.c bench/native/benchmark.h $(CNATS)/build-tls/lib/libnats_static.a
	$(CC) -O3 -std=c11 -Wall -Wextra -Werror -I$(CNATS)/src $(filter %.c %.a,$^) -pthread -lssl -lcrypto -o $@

bench/bin/rust-nats: bench/native/control.rs Makefile
	mkdir -p bench/bin
	rustc --edition 2024 -D warnings -C opt-level=3 -C overflow-checks=yes $< -o $@

server: $(SERVER)
	$(SERVER) -a 127.0.0.1 -p 4222

# Run a throwaway development broker. Never share state with an existing server.
server-js: $(SERVER)
	@store=$$(mktemp -d) || exit 1; \
	trap 'rm -rf -- "$$store"' EXIT; \
	$(SERVER) -a 127.0.0.1 -p 4222 -js -sd "$$store"

demo: build $(SERVER)
	python3 bench/run.py demo

cli-demo: build $(SERVER)
	PYTHONPATH=. python3 tests/test_quickstart.py

build-examples:
	mkdir -p bench/bin
	blood build $(BLOOD_RELEASE_FLAGS) sample.main -o bench/bin/sample

examples: $(SERVER) build-examples
	PYTHONPATH=. python3 tests/examples.py bench/bin/sample

verify:
	mkdir -p bench/bin
	blood build $(BLOOD_RELEASE_FLAGS) verify.main -o bench/bin/verify

.PHONY: push-pressure pull-pressure
pull-pressure: verify $(SERVER)
	PYTHONPATH=. python3 tests/test_pressure.py --pull $(ARGS)

push-pressure: verify $(SERVER)
	PYTHONPATH=. python3 tests/test_pressure.py $(ARGS)

integration: build verify $(SERVER) bench/bin/interop bench/bin/authfixture
	python3 -m unittest discover -s tests -v

.PHONY: asan ubsan tsan pool-probe shared-probe
# Use the pinned runtime throughout. The standalone probes also exercise
# task cleanup and shared references without a NATS connection.
asan: export ASAN_OPTIONS = detect_leaks=1:halt_on_error=1
asan: export LSAN_OPTIONS =
asan: export BLOOD_RT_NOCACHE = 1
ubsan: export UBSAN_OPTIONS = halt_on_error=1:print_stacktrace=1
tsan: export TSAN_OPTIONS = halt_on_error=1
asan ubsan tsan: export DEBUGINFOD_URLS =
asan: pool-probe
tsan: shared-probe
asan ubsan tsan: $(SERVER) bench/bin/interop bench/bin/authfixture
	BLOOD_NO_VERDICT_CACHE=1 blood test --engine native --$@
	blood build --dev --$@ --symbols -o bench/bin/cli-$@
	blood build --dev --$@ --symbols verify.main -o bench/bin/verify-$@
	blood build --dev --$@ --symbols sample.main -o bench/bin/sample-$@
	PYTHONPATH=. python3 tests/examples.py bench/bin/sample-$@
	BLOOD_NATS_SANITIZER=$@ python3 -m unittest discover -s tests -v

shared-probe:
	mkdir -p bench/bin
	blood build --dev --tsan --symbols poolprobe.main -o bench/bin/shared-probe
	DEBUGINFOD_URLS= bench/bin/shared-probe shared

pool-probe:
	mkdir -p bench/bin
	blood build --dev --asan --symbols poolprobe.main -o bench/bin/pool-probe
	DEBUGINFOD_URLS= BLOOD_RT_NOCACHE=1 LSAN_OPTIONS= bench/bin/pool-probe

bench/bin/interop: $(wildcard bench/interop/*.go) bench/go.mod bench/go.sum
	mkdir -p bench/bin
	cd bench && $(GO) build -buildvcs=false -o bin/interop ./interop

# Extracted source archives have already passed the Git tree check.
check: $(if $(wildcard .git),repo-check) native-check
	python3 -W error -m tools.checks
	python3 -W error tools/api.py --check

test: check integration examples bench/bin/go-nats
	cd bench && $(GO) vet -buildvcs=false ./...
	cd tests/authfixture && $(GO) vet -buildvcs=false ./...
	python3 bench/run.py test --interop-only

# The upstream ports are scored separately. Strict runs return nonzero
# for anything short of a full pass, including skipped and partial cases.
.PHONY: conformance conformance-regression conformance-reference conformance-report
.PHONY: conformance-inventory conformance-check
conformance-inventory:
	cd bench && $(GO) mod download github.com/nats-io/nats.go
	cd bench && $(GO) run ../conformance/inventory.go | cmp - ../conformance/upstream.tsv
	python3 conformance/run.py --missing

conformance-check: conformance-inventory
	cd conformance/vectors && $(GO) run . | cmp - samples.json
	cd conformance/vectors && $(GO) vet ./...
	cd bench && $(GO) vet ../conformance/inventory.go
	cd bench && $(GO) vet ../conformance/peer/main.go
	python3 -W error conformance/test_harness.py

conformance: conformance-inventory $(SERVER) bench/bin/authfixture
	python3 conformance/run.py $(ARGS)

conformance-regression: conformance-inventory $(SERVER) bench/bin/authfixture
	python3 conformance/run.py --compare conformance/current.json $(ARGS)

conformance-reference: conformance-inventory $(SERVER)
	python3 conformance/reference.py $(ARGS)

conformance-report:
	python3 conformance/report.py $(ARGS)

bench: build $(SERVER) $(BASELINES)
	python3 bench/run.py bench $(ARGS)

bench/bin/measure: bench/native/measure.c
	mkdir -p bench/bin
	$(CC) -O2 -Wall -Wextra -Werror $< -o $@

.PHONY: compare check-before
check-before:
	@test -f "$(BEFORE)" && test -x "$(BEFORE)" || \
		{ echo 'Set BEFORE=/path/to/a/previous/nats executable' >&2; exit 2; }

compare: check-before build $(SERVER) bench/bin/measure
	python3 bench/compare.py "$(BEFORE)" ./nats $(ARGS)

.PHONY: jsbench
jsbench: build $(SERVER) bench/bin/go-nats bench/bin/measure
	python3 bench/jetstream.py $(ARGS)

.PHONY: ingest sharedbench reusebench
ingest: build $(SERVER) bench/bin/measure
	python3 bench/variants.py ingest $(ARGS)

reusebench: build $(SERVER) bench/bin/measure
	python3 bench/variants.py reuse $(ARGS)

sharedbench: build $(SERVER) bench/bin/go-nats bench/bin/measure
	python3 bench/variants.py shared $(ARGS)

.PHONY: soak
soak: verify $(SERVER)
	python3 bench/soak.py $(ARGS)

bench/bin/authfixture: $(wildcard tests/authfixture/*.go) tests/authfixture/go.mod tests/authfixture/go.sum
	mkdir -p bench/bin
	cd tests/authfixture && $(GO) build -buildvcs=false -o ../../bench/bin/authfixture .

ASYNC_RUST := bench/async-rust
ASYNC_BIN := bench/bin/async-nats-bench

$(ASYNC_BIN): $(wildcard $(ASYNC_RUST)/src/*.rs) $(ASYNC_RUST)/Cargo.toml $(ASYNC_RUST)/Cargo.lock
	cargo build --release --locked --manifest-path $(ASYNC_RUST)/Cargo.toml --target-dir bench/bin/cargo
	cp bench/bin/cargo/release/async-nats-bench $@

.PHONY: rust-compare rust-matrix suite suite-check
RUST_PROFILE ?= stock
rust-compare: build $(SERVER) bench/bin/go-nats bench/bin/measure
	cargo build --locked --profile $(RUST_PROFILE) --manifest-path $(ASYNC_RUST)/Cargo.toml --target-dir bench/bin/cargo
	python3 bench/rust_compare.py --rust-profile $(RUST_PROFILE) $(ARGS)

rust-matrix: check-before build $(SERVER) bench/bin/go-nats bench/bin/measure
	cargo build --locked --profile stock --manifest-path $(ASYNC_RUST)/Cargo.toml --target-dir bench/bin/cargo
	cargo build --locked --profile full-lto --manifest-path $(ASYNC_RUST)/Cargo.toml --target-dir bench/bin/cargo
	python3 bench/rust_matrix.py --before "$(BEFORE)" $(ARGS)

suite: build $(SERVER) $(BASELINES) $(ASYNC_BIN) bench/bin/measure
	python3 bench/suite.py $(ARGS)

suite-check: build $(SERVER) $(BASELINES) $(ASYNC_BIN) bench/bin/measure
	python3 bench/run.py test
	python3 bench/test_report.py
	python3 -W error bench/test_ack.py
	python3 -W error bench/test_rust.py --live
	rustfmt --edition 2024 --check bench/native/control.rs
	cargo fmt --manifest-path $(ASYNC_RUST)/Cargo.toml --check
	cargo clippy --locked --release --manifest-path $(ASYNC_RUST)/Cargo.toml --target-dir bench/bin/cargo -- -D warnings
	@set -eu; tmp="$$(mktemp -d)"; trap 'rm -rf "$$tmp"' EXIT; \
	python3 bench/suite.py --runs 1 --quick --size 128 --size 224731 --output "$$tmp/tcp.json"; \
	python3 bench/suite.py --runs 1 --quick --tls --storage file --size 128 --size 224731 --output "$$tmp/tls.json"

.PHONY: replicated matrix report rust-report report-check
replicated: build $(SERVER) $(BASELINES) $(ASYNC_BIN) bench/bin/measure
	python3 bench/replicated.py $(ARGS)

# Run sequentially. Replicated trials share one cluster per workload.
matrix: export MATRIX_BLOOD_FLAGS := $(BLOOD_RELEASE_FLAGS)
# A resume must use the same executables, even if a rebuild would change
# only the linker build ID. The runner checks all recorded inputs first.
ifeq ($(filter --resume --dry-run,$(ARGS)),)
matrix: build verify $(SERVER) $(BASELINES) $(ASYNC_BIN) bench/bin/measure
endif
matrix:
	python3 bench/matrix.py $(ARGS)

report:
	python3 bench/report.py $(ARGS)

rust-report:
	python3 bench/rust_report.py $(ARGS)

report-check:
	python3 -W error bench/test_report.py
	python3 -W error bench/test_rust.py
