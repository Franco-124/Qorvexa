# 0012. An execution starts where the name of the agent starts

- **Status:** Accepted (2026-12-29)
- **Date:** 2026-12-29
- **Spec:** §9 (agent and workflow analytics)

## Context

Agent and workflow analytics need a number of executions, to show the cost per execution. `API_CONTRACTS.md` counted the
spans of `kind` `agent` or `workflow`. The SDK sends the names in another way: `qx.trace("...", agent="support-agent")`, the
form of the Quickstart, creates a span of `kind` `trace`, and every child inherits the name. With the old rule that agent had
no executions, and a `kind="agent"` step inside it counted as one.

## Decision

An execution of an agent is a span whose `agent_name` is not the one of its parent. The same rule applies to
`workflow_name`. `kind` does not matter.

- A root span with a name is one execution. The children that inherit the name are part of it.
- A child that overrides the name starts an execution of the other agent.
- While the parent has not arrived, its child counts as an execution. The number corrects itself when the parent arrives.

## Consequences

- The Quickstart has executions and a cost per execution.
- The query reads the parent of each named span by primary key. It stays inside the limits of
  [ADR 0010](0010-postgres-only-analytics.md).
- An agent that calls itself again counts once, because the name does not change.

## Alternatives considered

- **Spans of `kind` `agent` or `workflow`:** zero executions for the documented usage.
- **Traces with the name:** misses the agents of a multi-agent trace, which only appear in child spans.
