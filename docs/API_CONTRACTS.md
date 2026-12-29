# Qorvexa API Contracts

- **Status:** Accepted (Phase 0, 2026-12-15)
- **Base path:** `/api/v1` · **Format:** JSON (UTF-8)
- **Related:** [EVENT_SCHEMA.md](EVENT_SCHEMA.md) (ingestion wire format) · [DATA_MODEL.md](DATA_MODEL.md) · [ADR 0006](adr/0006-authentication-realms.md)

This document is the contract between the backend, the dashboard and the SDK. The backend's OpenAPI document
(`GET /api/v1/openapi.json`) must match it: `backend/tests/test_api_contract.py` compares endpoints, statuses, query parameters,
body fields and response examples, and CI fails when they diverge.

## 1. Conventions

### 1.1 Authentication realms

| Realm | Credential | Endpoints |
|---|---|---|
| Public | none | `GET /health`, `GET /api/v1/health`, `POST /api/v1/auth/login` |
| Ingestion | `Authorization: Bearer qvx_<prefix>_<secret>` | `POST /api/v1/events`, `POST /api/v1/events/batch` |
| Admin | Session cookie `qorvexa_session` | Every other endpoint |

A credential from one realm is never accepted by another. Admin requests with methods other than `GET`, `HEAD` and
`OPTIONS` must also send `X-Qorvexa-CSRF: 1`, and their `Origin` (when present) must match the origin of
`QORVEXA_PUBLIC_URL`; otherwise they get `403 forbidden`. A request without a valid session gets `401` first.

### 1.2 Errors

Every non-2xx response has the same shape, except `503` from `/api/v1/health`, which keeps the health body (§2):

```json
{
  "error": {
    "code": "validation_error",
    "message": "Human-readable summary without secrets or internals.",
    "details": [{ "field": "name", "issue": "must be 1-120 characters" }]
  },
  "request_id": "01JF3Q9W8M2V6K4T7R5N0P1XYZ"
}
```

| HTTP | `code` | When |
|---|---|---|
| 400 | `bad_request` | Malformed JSON, invalid cursor, query parameter value outside its fixed list |
| 401 | `unauthenticated` | Missing, invalid, expired or revoked credential |
| 403 | `forbidden` | Valid credential, wrong realm or failed CSRF/Origin check |
| 404 | `not_found` | Resource does not exist **or belongs to another project** (never reveal which) |
| 409 | `conflict` | Duplicate slug, overlapping price range |
| 413 | `payload_too_large` | Body over `QORVEXA_MAX_BODY_BYTES` (default 1 MiB) or batch over 500 records |
| 415 | `unsupported_media_type` | Not `application/json` |
| 422 | `validation_error` | Schema or business rule violation (`details` lists fields) |
| 429 | `rate_limited` | Token bucket exhausted; `Retry-After` header in seconds |
| 500 | `internal_error` | Unexpected failure; details only in server logs, correlated by `request_id` |
| 503 | `unavailable` | Database unreachable; SDK retries |

No response may be stored (`Cache-Control: no-store`).

Every response carries `X-Request-ID`: the client's value when it is 1–128 characters of `[A-Za-z0-9._:-]`,
otherwise a newly generated ULID. The same value is the `request_id` of error bodies and server logs.

### 1.3 Pagination

Lists use opaque cursors:

```text
GET /api/v1/traces?project_id=...&limit=50&cursor=eyJ0IjoiMjAyNi0xMi0xNVQxMjowMDowMFoiLCJpZCI6Ii4uLiJ9
```

```json
{ "data": [ ... ], "next_cursor": "eyJ0Ijoi...", "has_more": true }
```

`limit` defaults to 50, maximum 200. Cursors are stable under concurrent inserts (keyset on the sort field and the ID).

### 1.4 Time and filters

- Timestamps are RFC 3339 in UTC with `Z`, microsecond precision: `2026-12-15T12:00:00.123456Z`.
- Time-bounded endpoints take `from` and `to` (default: last 24 h; maximum range 90 days; `from < to`).
- Common filters, all optional and combinable: `provider`, `model`, `agent`, `workflow`, `environment`, `status`
  (`success` | `error`), and `metadata.<key>=<value>` (exact string match, up to 5 pairs).
  Analytics over spans compare the values of each span; [§7](#7-traces) says how they match a trace.
- Money is a **string** decimal to avoid float rounding: `"amount": "0.0012450000"`. Unknown is `null`, never `"0"`.

## 2. Health

| Method | Path | Response |
|---|---|---|
| `GET` | `/health` | `200 {"status": "ok"}` when the process is up (liveness) |
| `GET` | `/api/v1/health` | `200 {"status": "ok", "database": "ok", "version": "0.1.0", "schema_versions": [1]}`; `503` with the same body and `"status"` and `"database"` set to `"unavailable"` |

## 3. Admin authentication

| Method | Path | Body | Success |
|---|---|---|---|
| `POST` | `/api/v1/auth/login` | `{"email", "password"}` | `204`, sets `qorvexa_session` cookie |
| `POST` | `/api/v1/auth/logout` | — | `204`, revokes session, clears cookie |
| `GET` | `/api/v1/auth/me` | — | `200 {"id", "email", "is_admin"}` |
| `POST` | `/api/v1/auth/password` | `{"current_password", "new_password"}` | `204`; revokes every session and sets a new cookie for this client |

- Login failures always return `401 unauthenticated` with the same message, whether the email exists or not.
- Login is limited to 5 attempts per minute per IP and per email (`429`).
- `new_password`: 12–128 characters. A wrong `current_password` is `422` with `details` on `current_password`.
- The cookie is `HttpOnly`, `SameSite=Lax`, `Path=/`, and `Secure` when `QORVEXA_PUBLIC_URL` is `https`. Sessions end
  after 12 h without requests, 7 days after login, on logout, or on a password change.

## 4. Projects

| Method | Path | Body | Success |
|---|---|---|---|
| `POST` | `/api/v1/projects` | `{"name", "slug"?, "content_capture_enabled"?, "retention_days"?}` | `201` Project |
| `GET` | `/api/v1/projects` | — | `200 {"data": [Project]}` (non-deleted, by name) |
| `GET` | `/api/v1/projects/{project_id}` | — | `200` Project |
| `PATCH` | `/api/v1/projects/{project_id}` | any subset of `name`, `slug`, `content_capture_enabled`, `retention_days` | `200` Project |
| `DELETE` | `/api/v1/projects/{project_id}` | — | `202`; keys revoked now, data purged in background |

```json
{
  "id": "0193c6f0-5b1e-7c2a-9d40-6e2f1a8b9c3d",
  "name": "Support agent",
  "slug": "support-agent",
  "content_capture_enabled": false,
  "retention_days": null,
  "effective_retention_days": 30,
  "created_at": "2026-12-15T12:00:00.000000Z",
  "updated_at": "2026-12-15T12:00:00.000000Z"
}
```

- `slug` is generated from `name` when omitted: accents are dropped and other characters become hyphens. A name that
  leaves nothing to generate from is `422` on `slug`. A slug in use, sent or generated, is `409`; deleting a project frees it.
- `name` is trimmed and cannot contain control characters.
- `PATCH` changes only the fields it receives. `null` is valid only for `retention_days`, which goes back to the default.
- `effective_retention_days` is `retention_days`, or `QORVEXA_RETENTION_DAYS` when that is `null`; `0` keeps data forever.

Rules for each field: [DATA_MODEL.md §3](DATA_MODEL.md#3-tenancy).

## 5. API keys

| Method | Path | Body | Success |
|---|---|---|---|
| `POST` | `/api/v1/projects/{project_id}/keys` | `{"name"}` | `201` Key **with `secret`** |
| `GET` | `/api/v1/projects/{project_id}/keys` | — | `200 {"data": [Key]}` without secrets |
| `DELETE` | `/api/v1/projects/{project_id}/keys/{key_id}` | — | `204`; effective immediately |

```json
{
  "id": "0193c6f1-0a2b-7d3e-8f4a-5b6c7d8e9f01",
  "name": "production-api",
  "prefix": "a1B2c3D4",
  "secret": "qvx_a1B2c3D4_8Hq2...redacted...",
  "created_at": "2026-12-15T12:01:00.000000Z",
  "last_used_at": null,
  "revoked_at": null
}
```

`secret` appears **only** in the creation response. It is never logged and cannot be retrieved again.
The list is newest first and includes revoked keys. Revoking a key again is `204` and keeps the first `revoked_at`.

## 6. Ingestion

| Method | Path | Body | Success |
|---|---|---|---|
| `POST` | `/api/v1/events/batch` | `{"schema_version": 1, "sdk": {...}, "records": [...]}` | `202` Ingest result |
| `POST` | `/api/v1/events` | one record, same envelope with `records` of length 1 | `202` Ingest result |

The envelope and record formats are defined in [EVENT_SCHEMA.md](EVENT_SCHEMA.md).

```json
{
  "accepted": 48,
  "duplicates": 1,
  "rejected": [
    { "index": 7, "event_id": "0193c6f2-...", "code": "validation_error", "message": "llm: is only allowed when kind is llm" }
  ]
}
```

- `202` is returned whenever the batch was authenticated and parsed, even if some records were rejected.
  Rejections are per record; the rest of the batch is stored.
- The whole request fails only for: `400`, `401`, `413`, `415`, `422` (envelope invalid), `429`, `503`.
- Limits: 500 records per request, 1 MiB body, rate limit `QORVEXA_INGEST_RATE_PER_KEY` (default 200 requests/s per key,
  burst of twice the rate).
- `project_id` is taken from the API key; a `project_id` field in a record is ignored.

## 7. Traces

All endpoints require `project_id`.

| Method | Path | Query | Success |
|---|---|---|---|
| `GET` | `/api/v1/traces` | `project_id`, time range, common filters, `limit`, `cursor`, `sort` (`start_time` \| `-start_time` \| `-cost` \| `-duration`) | `200` page of TraceSummary |
| `GET` | `/api/v1/traces/{trace_id}` | `project_id` | `200` TraceDetail |
| `GET` | `/api/v1/traces/{trace_id}/spans` | `project_id` | `200 {"data": [Span], "events": [Event]}` |

**TraceSummary**

```json
{
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "name": "customer-support-agent",
  "status": "success",
  "agent_name": "support-agent",
  "workflow_name": "customer-support",
  "environment": "production",
  "start_time": "2026-12-15T12:00:00.000000Z",
  "duration_ms": 4210.5,
  "span_count": 7,
  "llm_call_count": 3,
  "error_count": 0,
  "providers": ["openai"],
  "tokens": { "input": 5230, "output": 812, "cached_input": 1024, "reasoning": 0, "unknown_count": 0 },
  "cost": { "amount": "0.0042130000", "currency": "USD", "unavailable_count": 0, "estimated_count": 0, "complete": true }
}
```

- The time range selects traces by `start_time`; the default `sort` is `-start_time`. A cursor is only valid for the `sort`
  that produced it.
- `agent`, `workflow`, `environment` and `status` compare the trace itself, whose values come from its root span.
  `provider` and `model` match when one LLM call has both; `metadata.*` matches when one span has every pair.
- `tokens` and `cost.amount` add up known values only. They are `null` when no LLM call of the trace reported them, and `0`
  only when it is known: for example, a trace without LLM calls.
- `status` is `incomplete` while the root span has not arrived; `name` is then `null`.

**TraceDetail** = TraceSummary + `root_span_id` + `metadata`. **Span**:

```json
{
  "span_id": "00f067aa0ba902b7",
  "parent_span_id": "a3ce929d0e0e4736",
  "orphan": false,
  "kind": "llm",
  "name": "openai.chat.completions",
  "status": "success",
  "error": null,
  "start_time": "2026-12-15T12:00:01.000000Z",
  "duration_ms": 1250.2,
  "agent_name": "support-agent",
  "workflow_name": "customer-support",
  "provider": "openai",
  "model": "gpt-4.1-mini",
  "usage": { "input_tokens": 1000, "output_tokens": 500, "cached_input_tokens": 200, "cache_write_input_tokens": null, "reasoning_tokens": 0 },
  "cost": { "amount": "0.0011400000", "currency": "USD", "source": "calculated", "reason": null, "pricing_record_id": "0193c6..." },
  "metadata": { "customer_tier": "gold" },
  "content": null
}
```

`error` is `{"type", "message"}` or `null`. `content` is present only when it was captured ([ADR 0008](adr/0008-content-capture-double-opt-in.md)).
Spans are returned in `start_time` order; the client builds the tree from `parent_span_id`. Every span has `orphan`:
`true` when its parent has not arrived, so the client attaches it to the root. `usage` and `cost` are `null` on spans that
are not LLM calls.

**Event**: `{"event_id", "span_id", "name", "timestamp", "attributes"}`, in `timestamp` order.

## 8. Analytics

All endpoints take `project_id`, the time range and the common filters. Optional `interval` (`1m`, `5m`, `15m`,
`30m`, `1h`, `3h`, `6h`, `12h`, `1d`) sets time-series buckets. By default it is the shortest one that gives at most 60 points,
or `1d`; one that gives more than 1,500 points is `422`. Buckets start at multiples of the interval in UTC, so the first one can
start before the range. Buckets without calls are included.

| Method | Path | Query | Success |
|---|---|---|---|
| `GET` | `/api/v1/analytics/overview` | `project_id`, common filters, `interval` | `200` Totals + time series + distributions (below) |
| `GET` | `/api/v1/analytics/costs` | `project_id`, common filters, `interval`, `group_by` | `200` Cost time series, optionally `group_by=model\|provider\|agent\|workflow` |
| `GET` | `/api/v1/analytics/latency` | `project_id`, common filters, `interval` | `200` P50/P95/P99 and average latency time series of LLM spans |
| `GET` | `/api/v1/analytics/errors` | `project_id`, common filters, `interval` | `200` Error rate time series + top `error_type` values |
| `GET` | `/api/v1/analytics/models` | `project_id`, common filters | `200` One row per provider + model |
| `GET` | `/api/v1/analytics/agents` | `project_id`, common filters | `200` One row per `agent_name` |
| `GET` | `/api/v1/analytics/workflows` | `project_id`, common filters | `200` One row per `workflow_name` |

**Overview**

```json
{
  "range": { "from": "2026-12-14T12:00:00Z", "to": "2026-12-15T12:00:00Z", "interval": "30m" },
  "totals": {
    "cost": { "amount": "12.4810000000", "currency": "USD", "unavailable_count": 3, "estimated_count": 0, "complete": false },
    "tokens": { "input": 1520300, "output": 301200, "cached_input": 402000, "reasoning": 1200, "unknown_count": 0 },
    "requests": 2310,
    "traces": 512,
    "latency_ms": { "avg": 1180.4, "p50": 940.0, "p95": 3020.5, "p99": 6100.0 },
    "error_rate": 0.012
  },
  "series": [
    { "t": "2026-12-14T12:00:00Z", "cost": "0.2610000000", "tokens": 38100, "requests": 48, "errors": 0 }
  ],
  "by_provider": [{ "provider": "openai", "requests": 2000, "cost": "10.1200000000" }],
  "by_model": [{ "provider": "openai", "model": "gpt-4.1-mini", "requests": 1800, "cost": "6.0200000000" }],
  "recent_traces": [ "TraceSummary, up to 10" ]
}
```

`series[].tokens` adds input and output. `by_provider` and `by_model` are sorted by cost, the highest first. `cost` is `null`
when no call has a known one. `recent_traces` holds the latest first.

Definitions: `requests` = LLM spans; latency and error rate are computed over LLM spans; `traces` counts traces started
in the range. Rows in `models`, `agents` and `workflows` contain `requests` (or `executions` for agents and workflows),
`cost`, `cost_per_execution`, `tokens`, `latency_ms` and `error_rate`, and workflows also list `agents`.
An execution of an agent or workflow is a span with its name whose parent does not have it
([ADR 0012](adr/0012-agent-and-workflow-executions.md)).

**A row of `models`** (`200 {"data": [ModelRow]}`, the most expensive first)

```json
{
  "provider": "openai",
  "model": "gpt-4.1-mini",
  "requests": 1800,
  "cost": { "amount": "6.0200000000", "currency": "USD", "unavailable_count": 3, "estimated_count": 0, "complete": false },
  "cost_per_execution": "0.0033444444",
  "tokens": { "input": 1520300, "output": 301200, "cached_input": 402000, "reasoning": null, "unknown_count": 0 },
  "latency_ms": { "avg": 1180.4, "p50": 940.0, "p95": 3020.5, "p99": 6100.0 },
  "error_rate": 0.012
}
```

- The filters compare the own values of each LLM span, so `agent=planner` counts the calls of that agent and no others. For
  traces (`totals.traces`, `recent_traces`) they work as in [§7](#7-traces).
- `cost` and `tokens` have the shape of [§7](#7-traces). In a model row, `cost_per_execution` is the cost per request. Like
  `cost.amount`, it is a lower bound unless `cost.complete`, and `null` when no cost is known.
- A row of `agents` has `agent_name` and `executions` in place of `provider`, `model` and `requests`; a row of `workflows`
  has `workflow_name`, `executions` and `agents` (names). `cost` and `tokens` add up the LLM calls with that name; `latency_ms`
  and `error_rate` are those of the executions. The `provider` and `model` filters choose calls, not executions.
- A query longer than `QORVEXA_ANALYTICS_TIMEOUT_SECONDS` (default 10) stops and returns `503`.

**Costs.** Without `group_by` there is one group, `null`, with every call. With it, there is one per name, the most expensive
first, and `null` holds the calls without that name. Only the first 20 are returned; `omitted_groups` counts the rest.

```json
{
  "range": { "from": "2026-12-14T12:00:00Z", "to": "2026-12-15T12:00:00Z", "interval": "30m" },
  "groups": [
    {
      "group": "gpt-4.1-mini",
      "total": { "amount": "6.0200000000", "currency": "USD", "unavailable_count": 0, "estimated_count": 0, "complete": true },
      "series": [{ "t": "2026-12-14T12:00:00Z", "cost": "0.2610000000", "unavailable_count": 0 }]
    }
  ],
  "omitted_groups": 0
}
```

`cost` is `null` in a bucket whose calls have no known cost, and `0` in a bucket without calls.

**Latency** (milliseconds, `null` without calls)

```json
{
  "range": { "from": "2026-12-14T12:00:00Z", "to": "2026-12-15T12:00:00Z", "interval": "30m" },
  "series": [{ "t": "2026-12-14T12:00:00Z", "requests": 48, "avg": 1180.4, "p50": 940.0, "p95": 3020.5, "p99": 6100.0 }]
}
```

**Errors** (`top_errors` has at most ten types)

```json
{
  "range": { "from": "2026-12-14T12:00:00Z", "to": "2026-12-15T12:00:00Z", "interval": "30m" },
  "series": [{ "t": "2026-12-14T12:00:00Z", "requests": 48, "errors": 1, "error_rate": 0.0208 }],
  "top_errors": [{ "error_type": "RateLimitError", "count": 1 }]
}
```

## 9. Pricing

| Method | Path | Auth | Success |
|---|---|---|---|
| `GET` | `/api/v1/pricing` | Admin | `200 {"data": [PricingRecord]}`; `?provider=&model=&at=<timestamp>&include_history=true` |
| `GET` | `/api/v1/pricing/{provider}/{model}` | Admin | `200` record in effect now (or at `?at=`); matches aliases; `404` if none |
| `POST` | `/api/v1/pricing` | Admin | `201` PricingRecord; closes the previous open record for the same model. Body: the fields below without `id`, `effective_to` and `origin`; `aliases`, `long_context`, `currency`, `cached_input` and `cache_write` are optional |

```json
{
  "id": "0193c6f3-...",
  "provider": "openai",
  "model": "gpt-4.1-mini",
  "aliases": ["gpt-4.1-mini-2025-04-14"],
  "prices_per_million": { "input": "0.400000000", "cached_input": "0.100000000", "cache_write": null, "output": "1.600000000" },
  "long_context": null,
  "currency": "USD",
  "effective_from": "2025-04-14T00:00:00Z",
  "effective_to": null,
  "source": "bundled catalog 2026.12.1",
  "origin": "catalog"
}
```

Prices above are illustrative. `POST` requires `effective_from` later than the current record's `effective_from`, and aliases
that no other model of the provider uses; otherwise it returns `409`. It never edits or deletes existing records. Without
`at`, the list holds the prices in effect now; `include_history=true` returns every record and ignores `at`. `origin` is
`catalog` or `admin`.

`long_context` is `null` or `{"above_input_tokens": 100000, "prices_per_million": {...}}`: calls with more input tokens than
that pay those prices for every token ([ADR 0011](adr/0011-long-context-prices.md)).

## 10. Compatibility rules

- Additive changes only within `/api/v1`: new endpoints, new optional fields, new enum values for **output** fields.
  Clients must ignore unknown fields.
- Removing or renaming a field, changing a type, or tightening validation requires `/api/v2`.
- The ingestion endpoint accepts every released `schema_version`; the current one is `1`.
