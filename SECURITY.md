# Security policy

NATS for Blood is an independent, experimental client. The [maintainer](MAINTAINERS.md) targets fixes to `main`. There is no stable release or backport commitment. Include the full commit ID when reporting a problem with an experimental build such as 0.2.0. Check the [deployment notes](docs/testing.md#before-a-production-pilot) before a pilot.

## Report a vulnerability privately

**Keep vulnerability details, reproductions and logs out of public issues, pull requests and discussions.**

- On `ryanceicher/nats.blood`, use **Report a vulnerability** in the repository's security advisories when available. Follow [GitHub's private reporting guide](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately).
- If the button is unavailable, use an established private channel with [@ryanceicher](MAINTAINERS.md). If you have no private contact and issues are open, ask only for a private contact method. For a private copy, contact the person who provided it.

A useful private report includes the affected revision, Blood version, OS, AWS-LC version or archive digest, NATS Server version, transport, impact and a minimal reproduction using disposable credentials. Describe which privileges the client and broker had. Omit tokens, passwords, seeds, JWTs, private keys and live customer messages. Rotate any live credentials that were exposed.

## Operating the client

- Read the [connection and credential guide](docs/security.md). Require a verified TLS connection across trust boundaries. The native adapters statically link [pinned AWS-LC libraries](lib/package.blood). Rebuild to apply library updates. These bindings are unaudited and unsuitable for production.
- Pin the Git revision, review the native code and commit the Blood dependency lockfile. The compiler is [pre-alpha](https://github.com/anomalyco/blood/releases/tag/v0.0.28). Its guarantees can change.
- Scope subjects and JetStream API permissions to each application. Use an isolated broker for examples, integration tests, benchmark workloads and backup rehearsals.
- Treat server messages, event details, trace payloads, diagnostic archives and message subjects as potentially sensitive. Remove identifying data before sharing them.
