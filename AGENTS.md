# NATS for Blood

## Work protocol

- One problem per PR. For an issue, run `gh issue view <number-or-URL>`,
  reproduce on `main` in a clean checkout and link `Closes #<n>`.
- For a new idea, state Job, Scope, Not yours and Done check in four lines.
  Clarify ambiguities before editing. With a GitHub remote, use `gh issue create`
  before or with the PR unless the maintainer says otherwise.
- Always work on a dedicated branch or worktree. Never edit or push directly on
  `main` or use `--no-verify`. In a trusted clone run [`make install-hooks`](CONTRIBUTING.md#local-git-checks).
- Before a PR, run `make check`, [verify live](.agents/skills/verify-nats-blood/SKILL.md)
  or replay a real scenario, and get independent review of nontrivial diffs.
  Put before/after results and commands in the [PR](.github/pull_request_template.md).
- On the second occurrence, use `repo-guardrails` in `correct` mode to fix the
  cause. Use its read-only `help` mode for a workflow refresher.

## Working in Blood

Read the official skill before editing Blood. Use `.agents/skills/blood/SKILL.md`
or `~/.blood/toolchains/v0.0.30/share/skill/SKILL.md`. Run commands from the
workspace root in series. The compiler shares a store. Start with `blood guide`
and `blood guide list`. Check examples against the pinned compiler.

Use the [repository map](CONTRIBUTING.md#where-to-change-things) and
[client scopes](docs/client.md). Run `blood pkg fetch` before frozen or offline
builds. Iterate with `blood test`. Finish with `make check` and `blood build`
because tests can skip unreachable code. Smoke-test with `make demo`.

Use only disposable loopback brokers and test credentials. Preserve historical
[conformance](docs/conformance.md) results and record every intermittent attempt.
For a pin or package change follow the [toolchain checklist](docs/testing.md#changing-the-toolchain).

## Guardrails

| Rule | Enforcement |
| --- | --- |
| Topic branch and hook use | [Git hooks](tools/hooks.py), [Antigravity](.agents/hooks.json), protected branch after publication |
| Staged layout, Windows names and outgoing history | `make repo-check`, pre-push, [CI](.github/workflows/ci.yml), `make source-dist` |
| Library independence and diagnostics | [`make check`](tools/checks.py), `make tools-check`, `make package-check` |
| Local measurement files | [`check_outputs`](bench/run.py), `make report-check` |
| Public signatures and live guides | `make api` after declaration or line changes, then `make docs-check` |
| Client behavior | `make test`, `make conformance-regression`, [Windows checks](docs/windows.md) |
| Issue link or exception and evidence | [PR evidence](.github/workflows/pr-gate.yml) |
| Scope, proof quality and publication rule changes | Independent review and explicit maintainer review of publication rules |
