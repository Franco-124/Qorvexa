# 0002. Span-centric event model

- **Status:** Accepted (2026-12-15)
- **Date:** 2026-12-15
- **Spec:** §7.1, §7.3 (**corrects** the initial event type list)

## Context

§7.3 lists `trace_started`, `trace_completed`, `span_started`, `span_completed`, `llm_call`, `tool_call` and
`custom_event`. Taken literally this creates three problems:

1. Start/complete pairs double the write volume and force the backend to pair events and handle orphans.
2. An `llm_call` that is also wrapped in a span would be counted twice (§9.6 forbids this).
3. A "trace" has no data of its own that its root span does not already carry.

## Decision

The wire format has **two record types**:

| `event_type` | Meaning | Carries |
|---|---|---|
| `span` | A **finished** unit of work. Sent once, when it ends. | identity, `kind`, timing, status, error, usage and cost (only when `kind = llm`), metadata |
| `event` | A point-in-time occurrence inside a span (`client.capture()`). | name, timestamp, attributes |

A span has a `kind`: `trace` (root span), `agent`, `workflow`, `llm`, `tool`, `retrieval`, `custom`.

- A **trace** is the set of spans sharing a `trace_id`; its root is the span with `parent_span_id = null`.
- An **LLM call is a span with `kind = llm`** — never a separate record next to a span.
- `tool_call` from the spec maps to `kind = tool`; `custom_event` maps to `event_type = event`.
- The spec's `trace_started` / `span_started` events are **not** sent in v1. The envelope carries `schema_version: 1`
  so in-progress spans can be added later as a new `event_type` without breaking clients.

## Consequences

- One write per unit of work; no pairing state on the server; no double counting by construction.
- In-progress traces are not visible until their spans finish. Long-running agents show completed child spans as they
  arrive; the root appears when it ends. Accepted for the MVP.
- Maps directly onto OpenTelemetry spans and span events, which simplifies the v0.3 OpenTelemetry integration.

## Alternatives considered

- **Literal §7.3 event list:** more volume, pairing logic, orphan handling, double-count risk.
- **Separate `llm_call` record linked to a span:** two sources of truth for the same latency and cost.
