# 0005. Trace aggregation rule

- **Status:** Accepted (2026-12-15)
- **Date:** 2026-12-15
- **Spec:** §9.6, §10.4, §10.5

## Context

Agents, workflows and manual spans wrap LLM calls. If parent spans also carried tokens and cost, trace totals would
double count. Dashboards need trace totals fast, without scanning all spans on every list page.

## Decision

- **Only spans with `kind = llm` carry usage and cost.** The ingestion API rejects usage or cost on any other kind.
- Trace totals (tokens, cost, LLM call count, error count, span count) are the **sum over the trace's spans**,
  maintained in a `traces` row that is **updated incrementally at ingest**, only for spans that were newly inserted
  (duplicates do not increment). Updates use atomic `SET x = x + :delta` so concurrent batches are safe.
- Trace start = earliest span start; end = latest span end; name, status, agent and workflow come from the root span.
- Completeness is explicit:
  - `cost_amount` sums only known costs; `cost_unavailable_count` counts LLM spans without a cost.
  - The UI shows `≥ $X` with a warning when `cost_unavailable_count > 0`. A trace with no known cost shows "unavailable", never `$0`.
  - Token totals follow the same rule with `usage_unknown_count`.
- Agent, workflow and model analytics aggregate **spans**, not traces.

## Consequences

- No double counting by construction; trace lists read one row per trace.
- A span arriving after its root still updates the trace row. The trace row is created by whichever span arrives first.
- A future recompute (pricing backfill) must adjust trace rows in the same transaction as the spans.

## Alternatives considered

- **Compute totals on read:** simple but slow for trace lists and analytics on large projects.
- **Totals on every span kind with "self vs inclusive" fields:** more expressive, more error-prone; not needed for the MVP.
