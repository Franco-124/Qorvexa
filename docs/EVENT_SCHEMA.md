# Qorvexa Event Schema (wire format v1)

- **Status:** Accepted (Phase 0, 2026-12-15)
- **Used by:** `POST /api/v1/events/batch`, `POST /api/v1/events` ([API_CONTRACTS.md §6](API_CONTRACTS.md#6-ingestion))
- **Decisions:** [ADR 0002](adr/0002-span-centric-event-model.md) (span-centric model), [ADR 0003](adr/0003-identifiers-and-idempotency.md) (IDs), [ADR 0004](adr/0004-cost-accounting.md) (usage and cost)

This is the contract every SDK (Python now, TypeScript later) must produce. A machine-readable JSON Schema
([`schemas/event-v1.schema.json`](schemas/event-v1.schema.json)) is generated from the backend's Pydantic models. CI checks
that the file, the models and the tables below agree. The schema does not express every rule: dates, sizes in bytes and
rules between fields are only described here.

## 1. Envelope

```json
{
  "schema_version": 1,
  "sdk": { "name": "qorvexa-python", "version": "0.1.0" },
  "records": [ { "event_type": "span", "...": "..." } ]
}
```

| Field | Type | Rules |
|---|---|---|
| `schema_version` | integer | Required. `1`. Unknown versions → `422` for the whole request. |
| `sdk.name` | string | Required, 1–32 chars |
| `sdk.version` | string | Required, 1–32 chars |
| `records` | array | Required, 1–500 items. Each item is a `span` or an `event` record. |

## 2. Span record

A finished unit of work. Sent exactly once by the SDK, when the span ends (retries resend the identical record).

```json
{
  "event_type": "span",
  "event_id": "0193c6f2-7a1b-7c3d-9e4f-0a1b2c3d4e5f",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "span_id": "00f067aa0ba902b7",
  "parent_span_id": "a3ce929d0e0e4736",
  "kind": "llm",
  "name": "openai.chat.completions",
  "start_time": "2026-12-15T12:00:01.000000Z",
  "end_time": "2026-12-15T12:00:02.250200Z",
  "duration_ms": 1250.2,
  "status": "success",
  "error": null,
  "agent_name": "support-agent",
  "workflow_name": "customer-support",
  "environment": "production",
  "llm": {
    "provider": "openai",
    "model": "gpt-4.1-mini-2025-04-14",
    "usage": {
      "input_tokens": 1000,
      "output_tokens": 500,
      "cached_input_tokens": 200,
      "cache_write_input_tokens": null,
      "reasoning_tokens": 0,
      "details": { "prompt_tokens_details": { "audio_tokens": 0 } }
    },
    "reported_cost": null
  },
  "metadata": { "customer_tier": "gold" },
  "content": null
}
```

### 2.1 Fields

| Field | Type | Required | Rules |
|---|---|---|---|
| `event_type` | `"span"` | yes | |
| `event_id` | string | yes | UUID (v7 recommended), not nil. Idempotency key. |
| `trace_id` | string | yes | 32 lowercase hex, not all zeros |
| `span_id` | string | yes | 16 lowercase hex, not all zeros |
| `parent_span_id` | string \| null | yes | 16 hex, or `null` for the root span. Must differ from `span_id`. |
| `kind` | enum | yes | `trace`, `agent`, `workflow`, `llm`, `tool`, `retrieval`, `custom`. Root spans are usually `trace`. |
| `name` | string | yes | 1–256 chars |
| `start_time`, `end_time` | string | yes | RFC 3339 UTC. `end_time ≥ start_time`. `start_time` within the last 30 days and at most 10 min in the future. |
| `duration_ms` | number | yes | ≥ 0, ≤ 7 days. Measured with a monotonic clock; preferred over `end_time - start_time`. |
| `status` | enum | yes | `success` or `error` |
| `error` | object \| null | yes | Required when `status = error`: `{"type": 1–128 chars, "message": string \| null}`. Messages over 2048 chars are cut, not rejected. |
| `agent_name`, `workflow_name` | string \| null | no | 1–128 chars |
| `environment` | string \| null | no | 1–64 chars, `[A-Za-z0-9_.-]` |
| `llm` | object \| null | when `kind = llm` | Required for `llm`; **forbidden** for every other kind |
| `metadata` | object | no | Default `{}`. ≤ 64 keys, keys 1–64 chars, values string/number/boolean/null, serialized ≤ 16 KiB |
| `content` | object \| null | no | See [§4](#4-content-capture). Dropped unless the project allows content. |

### 2.2 `llm` object

| Field | Type | Required | Rules |
|---|---|---|---|
| `provider` | string | yes | Lowercase, 1–64 chars: `openai`, `anthropic`, or any other provider name |
| `model` | string | yes | 1–128 chars. The model the **provider reports** in its response; the requested model if no response. |
| `usage` | object \| null | yes | Normalized usage, below. `null` when the provider returned none. |
| `reported_cost` | object \| null | no | `{"amount": "0.0012", "currency": "USD"}` when the provider itself reports cost. `amount` is a decimal string, ≥ 0 and < 10⁶; rounded to 10 decimals; `currency` must be `USD`, the only one of the MVP |

Normalized `usage` ([ADR 0004](adr/0004-cost-accounting.md)). Every field is an integer from 0 to 10⁹ or `null` (unknown). **Never send `0` for an unknown value.**

| Field | Meaning |
|---|---|
| `input_tokens` | All input tokens, **including** cache reads and cache writes |
| `cached_input_tokens` | Subset of `input_tokens` read from a prompt cache |
| `cache_write_input_tokens` | Subset of `input_tokens` written to a prompt cache |
| `output_tokens` | All output tokens, **including** reasoning tokens |
| `reasoning_tokens` | Subset of `output_tokens` used for reasoning |
| `details` | Optional object with raw provider extras, ≤ 4 KiB; stored, not used for cost |

Validation: `cached_input_tokens + cache_write_input_tokens ≤ input_tokens` and `reasoning_tokens ≤ output_tokens`
when the values involved are known.

### 2.3 Provider normalization

| Normalized field | OpenAI (Chat Completions / Responses) | Anthropic (Messages) |
|---|---|---|
| `input_tokens` | `prompt_tokens` / `input_tokens` | `input_tokens + cache_read_input_tokens + cache_creation_input_tokens` |
| `cached_input_tokens` | `prompt_tokens_details.cached_tokens` / `input_tokens_details.cached_tokens` | `cache_read_input_tokens` |
| `cache_write_input_tokens` | `null` (not reported) | `cache_creation_input_tokens` |
| `output_tokens` | `completion_tokens` / `output_tokens` | `output_tokens` |
| `reasoning_tokens` | `completion_tokens_details.reasoning_tokens` / `output_tokens_details.reasoning_tokens` | `null` (included in `output_tokens`, not reported separately) |

Field names are verified against the official SDKs during Phase 1 and pinned by fixture tests recorded from real responses.

## 3. Event record

A point-in-time occurrence inside a trace, created with `client.capture()`.

```json
{
  "event_type": "event",
  "event_id": "0193c6f2-8b2c-7d4e-af50-1b2c3d4e5f60",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "span_id": "a3ce929d0e0e4736",
  "name": "cache.miss",
  "timestamp": "2026-12-15T12:00:00.900000Z",
  "attributes": { "key_prefix": "faq" }
}
```

| Field | Type | Required | Rules |
|---|---|---|---|
| `event_type` | `"event"` | yes | |
| `event_id` | string | yes | UUID, idempotency key |
| `trace_id` | string | yes | 32 hex |
| `span_id` | string \| null | yes | The span that was active, or `null` |
| `name` | string | yes | 1–256 chars |
| `timestamp` | string | yes | RFC 3339 UTC, same window as `start_time` |
| `attributes` | object | no | Same limits as `metadata` |

## 4. Content capture

Sent only when the SDK runs with `capture_content=True`; stored only if the project has `content_capture_enabled`
([ADR 0008](adr/0008-content-capture-double-opt-in.md)).

```json
"content": {
  "input": [{ "role": "user", "content": "Where is my order?" }],
  "output": [{ "role": "assistant", "content": "Your order shipped yesterday." }]
}
```

`input` and `output` are arbitrary JSON (messages, tool arguments, results). Each is truncated server-side to
`QORVEXA_MAX_CONTENT_CHARS` characters of serialized JSON (default 32 000). A side that is cut
is stored as a string, the start of its JSON text, and `content` gets `"truncated": true`.

## 5. Server-side processing

| Step | Rule |
|---|---|
| Project | Taken from the API key. Any `project_id` in a record is ignored. |
| Deduplication | Existing `(project_id, event_id)` → counted as `duplicate`. Existing `span_id` with a different `event_id` → rejected `conflict`. |
| Cost | Computed for `llm` spans only, with the price in effect at `start_time`. Precedence: `reported_cost` → `calculated` → `estimated` → `unavailable`. |
| Trace | Created by the first record that references it; totals updated only by newly inserted spans. |
| Ordering | None required. Children and events may arrive before their parent span. |
| Unknown fields | Ignored (forward compatibility), not stored. |
| NUL characters | Replaced with `U+FFFD` in every string and key: PostgreSQL cannot store them. |
| Numbers | A number outside the range of a double rejects its record. |

Rejected records report one `code` per record:

| `code` | Meaning |
|---|---|
| `validation_error` | A field violates the rules above (`message` names it) |
| `conflict` | `span_id` already stored with a different `event_id` |
| `timestamp_out_of_range` | Older than 30 days or more than 10 min in the future |

## 6. Complete minimal batch

```json
{
  "schema_version": 1,
  "sdk": { "name": "qorvexa-python", "version": "0.1.0" },
  "records": [
    {
      "event_type": "span", "event_id": "0193c6f2-0000-7000-8000-000000000001",
      "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736", "span_id": "a3ce929d0e0e4736", "parent_span_id": null,
      "kind": "trace", "name": "customer-support-agent",
      "start_time": "2026-12-15T12:00:00.000000Z", "end_time": "2026-12-15T12:00:04.210500Z", "duration_ms": 4210.5,
      "status": "success", "error": null, "agent_name": "support-agent", "llm": null, "metadata": {}
    },
    {
      "event_type": "span", "event_id": "0193c6f2-0000-7000-8000-000000000002",
      "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736", "span_id": "00f067aa0ba902b7", "parent_span_id": "a3ce929d0e0e4736",
      "kind": "llm", "name": "anthropic.messages.create",
      "start_time": "2026-12-15T12:00:01.000000Z", "end_time": "2026-12-15T12:00:03.100000Z", "duration_ms": 2100.0,
      "status": "success", "error": null, "agent_name": "support-agent",
      "llm": {
        "provider": "anthropic", "model": "claude-sonnet-5-5",
        "usage": { "input_tokens": 2400, "cached_input_tokens": 2000, "cache_write_input_tokens": 0, "output_tokens": 310, "reasoning_tokens": null }
      },
      "metadata": {}
    }
  ]
}
```
