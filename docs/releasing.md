# Preparing a release

This is an independent community client. The workspace version is a development identifier until a maintainer publishes a release. The local checks below leave the checkout's tags and remotes alone. The [published tag check](#verify-the-published-tag) needs a public release.

## Review the candidate

1. Review the [changelog](../CHANGELOG.md), public API and migration notes. For a new version, update [the library manifest](../lib/package.blood), [the client version](../lib/core/options.blood) and [the CLI manifest](../package.blood) together. Refresh any filenames in examples and release notes. Follow [Semantic Versioning](https://semver.org/) and flag breaking changes, especially during the `0.y.z` series.
2. Confirm the Blood pin, supported platform, native dependencies, [capability grants](../lib/README.md), [license](../LICENSE) and [notices](../NOTICE). Include the [upstream test license](../conformance/LICENSE) in the full source distribution. Review the [security policy](../SECURITY.md) and confirm how private reports will reach the maintainer.
3. Review the diff and the tracked file list. Run `make api docs-check`, inspect `git status --short`, run `git diff --check` and scan the history with `gitleaks git --redact`. Stage deliberate edits and run [`make repo-check`](../CONTRIBUTING.md#local-git-checks) before committing. The packager repeats the checks against the exact commit it archives.
4. Check [CI and the extended test matrix](testing.md#reproduce-ci) for the candidate, including `make compat` and sanitizer results. Examine the [conformance comparison](conformance.md) against the pinned Go client. Record skips and partial ports. Reproduce any performance claims on the build being described.

### Review public declarations

Run `python3 tools/api.py --diff HEAD` before committing, or replace `HEAD` with the previous local release tag when preparing a release. Both generated references must be present at the chosen revision. The tool reads the old documents directly from Git and asks the pinned compiler for the current declarations. It ignores file movements, line numbers and prose edits.

Review additions as well as removals. A new required field or service method can break downstream builds. Check defaults, units, error behavior, capabilities and ownership changes. This comparison cannot establish source or behavior compatibility. Compile representative applications against the candidate and list migration steps in the changelog.

## Build from a committed tree

Use the [build prerequisites](testing.md#reproduce-ci), including Git and Python 3.11.4 or newer. The archive checks use [Python’s data extraction filter](https://docs.python.org/3.11/library/tarfile.html#extraction-filters).

```sh
git rev-parse HEAD
make release-check
cd "dist/releases/$(git rev-parse HEAD)"
sha256sum -c SHA256SUMS
```

[The packager](../tools/release.py) reads `HEAD` once. Review its printed commit ID. Changes outside that commit are excluded. It compares the [Git archive](https://git-scm.com/docs/git-archive) to the tracked inventory, accepts regular files, preserves executable bits and normalizes paths, ordering, ownership and timestamps. Both archives reject [reserved Windows names](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file) and case-insensitive path conflicts, even on Linux. The compressed bytes are checked for repeatability on the same packaging toolchain.

The check runs `make test demo docs-check conformance-check starter-check package-check` in an extracted tree, builds fresh distributions twice and compares the resulting bytes. It requires a working compiler, Go module access or populated caches, and permission to bind loopback sockets. The full upstream port suite is a separate check. `make source-dist` stages the same files without running the builds and tests. Running either target again checks existing bytes and leaves any signatures in place.

| File | Purpose |
| --- | --- |
| `blood-nats-VERSION-source.tar.gz` | Complete source tree, including CLI, tests, documentation and attribution |
| `blood-nats-VERSION.tar.gz` | [Starter workspace](starter.md) with the library, examples and API reference |
| `blood-nats-VERSION.tar.gz.sha256` | Starter-only checksum |
| `source.json` | Version, commit, compiler pin and archive names |
| `SHA256SUMS` | SHA-256 digests of the four files above |

The source tarball has no Git history. Install from a Git remote using the published revision or tag and `--path lib`. For a local standalone project, use the starter workspace.

## Public handoff

Include [the evidence checker](../tools/pr_gate.py) in the first public commit. The [PR workflow](../.github/workflows/pr-gate.yml) runs the copy from the base commit. Review changes to that workflow separately from its result.

Use [branch protection](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) on `main` to require pull requests and the **Client and packages**, **nats.go test ports** and **PR evidence** checks. Confirm all three names on a test PR and limit bypass permissions. The client job checks incoming commits, including files deleted in later commits. Keep publication permissions with the maintainer and review changes to the checks themselves.

The intended repository is `ryanceicher/nats.blood`. The [maintainer](../MAINTAINERS.md) can review the local archives and test results before publishing. Keep the [revision-based install](../README.md#add-the-client-to-an-application) available until the tag can be fetched.

Review the history that would become visible with the branch. The source archive contains only the selected tree. Once the repository is public, [configure private vulnerability reporting](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository) in GitHub's Advanced Security settings. Confirm that a non-maintainer can find **Report a vulnerability** and that the maintainer receives notifications before announcing the release. Adding `SECURITY.md` alone does not enable the form.

For an approved public release, use a reviewed commit, a signed `vVERSION` tag and an authenticated copy of the checksums. A checksum alone does not identify the publisher. Keep the signed tag and files immutable. Publish corrections under a new version. Provide the verified Git URL and revision, install instructions, changes to defaults, supported server versions, test results and known limitations in the release notes. Identify the project as a community client and avoid implying NATS maintainer endorsement.

### Verify the published tag

Only after `v0.2.0` is available on GitHub, try the following in a fresh directory with an empty package cache.

```sh
blood new hello
cd hello
blood toolchain use 0.0.30
blood pkg add github:ryanceicher/nats.blood@v0.2.0 --path lib --name nats \
  --allow-ffi --caps Clock,Env,Fs,Net,Random,Scheduler
blood pkg lock
blood pkg fetch
```

Compare the resolved commit in `package.lock` with `source.json`. Run the [README example](../README.md#publish-and-subscribe) against a disposable server. Once the command works from GitHub, include it in the release notes and README. A local fixture verifies the package layout and tag handling separately.
