# Architecture Decision Records

Each ADR records one significant decision: its context, the decision, and its consequences.
[MASTER_SPEC.md](../MASTER_SPEC.md) remains the authoritative specification; ADRs refine it where it leaves room, and
explicitly flag every place where they **correct** it.

| # | Decision | Status |
|---|---|---|
| [0001](0001-modular-monolith-monorepo.md) | Modular monolith in a monorepo | Accepted |
| [0002](0002-span-centric-event-model.md) | Span-centric event model | Accepted |
| [0003](0003-identifiers-and-idempotency.md) | Identifiers and idempotency | Accepted |
| [0004](0004-cost-accounting.md) | Cost accounting and pricing registry | Accepted |
| [0005](0005-trace-aggregation.md) | Trace aggregation rule | Accepted |
| [0006](0006-authentication-realms.md) | Two authentication realms: admin session and project API keys | Accepted |
| [0007](0007-implicit-default-workspace.md) | Implicit default workspace | Accepted |
| [0008](0008-content-capture-double-opt-in.md) | Content capture requires double opt-in | Accepted |
| [0009](0009-sdk-transport.md) | SDK transport: background worker with bounded queue | Accepted |
| [0010](0010-postgres-only-analytics.md) | Analytics and retention on PostgreSQL only | Accepted |
| [0011](0011-long-context-prices.md) | Two price tiers for long prompts (amends 0004) | Accepted |
| [0012](0012-agent-and-workflow-executions.md) | An execution starts where the name of the agent starts | Accepted |

New ADRs: copy [0000-template.md](0000-template.md) and take the next number.
