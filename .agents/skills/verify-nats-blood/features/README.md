# Live client features

Use [Launch and Doctor](../SKILL.md#launch) from the repository root with `PYTHONPATH=.`. The driver starts empty loopback brokers. Use the subjects, keys and worker names below only inside those fixtures. No existing account, cluster or credentials are needed.

| Journey | Driver argument |
| --- | --- |
| [Publish, subscribe and request a reply](core.md) | `core` |
| [Confirm delivery and read back stored data](stores.md) | `stores` |
| [Exchange messages with nats.go](interop.md) | `interop` |
| [Handle refusals and verify peer identity](access.md) | `access` |

Prefer CLI commands and observable broker state. Record the command and resulting state from each JSON transcript. Report failed or skipped entry points individually. A passing CLI check cannot establish that a different client path worked.

Use the Core journey as a guide for additions. Keep stable IDs when commands change.
