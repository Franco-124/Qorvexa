# Qorvexa Architecture

- **Status:** Accepted (Phase 0, 2026-12-15)
- **Spec:** [MASTER_SPEC.md](MASTER_SPEC.md) v1.1 · **Decisions:** [ADRs](adr/README.md)
- **Related:** [DATA_MODEL.md](DATA_MODEL.md) · [API_CONTRACTS.md](API_CONTRACTS.md) · [SDK_API.md](SDK_API.md) · [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)

This document describes how Qorvexa is built: its components, how data moves through them, where each guarantee is
enforced, and where the system is designed to grow.

## 1. Goals and non-goals

**Goals (MVP)**

- Show cost, tokens, latency and errors of LLM applications and agents, per call, trace, agent, workflow and model.
- Install on one machine with Docker Compose and see the first trace in under five minutes.
- Never break or slow down the instrumented application.
- Keep every byte of data on the operator's infrastructure.

**Non-goals (MVP)** — Cloud hosting, billing, multi-user and RBAC, alerting and budgets, framework integrations
(LangGraph, CrewAI…), TypeScript SDK, OpenTelemetry ingestion. The architecture leaves room for each; see [§9](#9-extension-points).

## 2. System overview

![Qorvexa system overview](diagrams/system-overview.png)

> Interactive version: [`diagrams/system-overview.html`](diagrams/system-overview.html) (download and open in a browser).

| Component | Runs in | Responsibility |
|---|---|---|
| **SDK** (`qorvexa`) | The user's application process | Create traces and spans, propagate context, instrument OpenAI/Anthropic, send finished records in batches |
| **Ingestion API** | `backend` container | Authenticate API keys, validate records, deduplicate, price LLM spans, persist |
| **Cost engine** | `backend` (pure package) | Normalize usage and calculate cost from the versioned pricing registry |
| **Management & Analytics API** | `backend` container | Admin auth, projects, API keys, pricing, traces and analytics queries |
| **Retention job** | `backend` container | Delete data older than each project's retention, once a day |
| **Dashboard** | `frontend` container | Next.js UI; proxies `/api/*` to the backend so the session cookie stays first-party |
| **PostgreSQL** | `postgres` container | The only stateful dependency: configuration, telemetry and pricing |

## 3. Core concepts

| Concept | Definition |
|---|---|
| **Project** | Isolation unit for data and API keys. Belongs to the default workspace ([ADR 0007](adr/0007-implicit-default-workspace.md)). |
| **Span** | One finished unit of work with a `kind`: `trace`, `agent`, `workflow`, `llm`, `tool`, `retrieval`, `custom` ([ADR 0002](adr/0002-span-centric-event-model.md)). |
| **Trace** | All spans sharing a `trace_id`. Its root span has no parent. Totals live in a `traces` row ([ADR 0005](adr/0005-trace-aggregation.md)). |
| **LLM span** | A span with `kind = llm`. The **only** kind that carries token usage and cost. |
| **Event** | A point-in-time record inside a span, created with `client.capture()`. |
| **Agent / workflow** | Names attached to spans and inherited by their children through context. Used for grouping, not separate objects. |
| **Pricing record** | Append-only price of one model for a time window ([ADR 0004](adr/0004-cost-accounting.md)). |

## 4. Components

### 4.1 SDK

Detailed public API: [SDK_API.md](SDK_API.md). Internals:

```text
qorvexa/
  client.py         Client: configuration, lifecycle, trace()/span()/capture()/flush()/close()
  config.py         Settings from arguments and QORVEXA_* environment variables
  context.py        contextvars: current trace, span, agent, workflow
  span.py           Span object, timing (monotonic clock), status, usage, metadata
  records.py        Wire format v1: span and event records, batch envelope (EVENT_SCHEMA.md)
  ids.py            trace/span/event ID generation (W3C hex IDs, UUIDv7)
  transport.py      Background worker, bounded queue, batching, retries (ADR 0009)
  sender.py         One HTTP attempt per batch (httpx); classifies sent / retry / dropped
  retry.py          Retry schedule: exponential backoff, full jitter, capped Retry-After
  usage.py          Normalized usage model shared by adapters
  providers/        openai.py, anthropic.py — instrument a client instance, normalize usage
```

- Context lives in `contextvars`, so nesting works across `await` automatically. Work handed to threads keeps the
  parent only when wrapped (`qorvexa.wrap_context(fn)`); process boundaries start new traces unless a `traceparent` is passed.
- Instrumentation wraps **a specific client instance** (`instrument_openai(client, qx)`), not the global module, so it never
  changes code the user did not opt in. The wrapper returns the provider's response object unchanged.
- Streaming responses are wrapped in a pass-through iterator; usage is read from the final chunk. If the provider does
  not report usage for a stream (OpenAI without `stream_options.include_usage`), usage stays unknown.
- Only dependency: `httpx`. Python 3.10+.

### 4.2 Backend

FastAPI application, one process, modules with explicit boundaries ([ADR 0001](adr/0001-modular-monolith-monorepo.md)):

| Module | Owns | Depends on |
|---|---|---|
| `core` | Settings, database engine and sessions, logging, error model, request IDs, time range, filters and cursors | — |
| `auth` | Admin user, sessions, login rate limit, CSRF checks, API key storage, verification and cache | `core` |
| `projects` | Workspace, projects, project settings, API key management endpoints | `core`, `auth` |
| `pricing` | Pure cost engine, pricing catalog loader, pricing repository | `core` |
| `ingestion` | Ingestion endpoints and their rate limit, batch validation, costs, content policy | `core`, `auth`, `projects`, `pricing`, `tracing` |
| `tracing` | Traces, spans and events: idempotent storage, trace totals, read models and endpoints, pagination | `core`, `projects` |
| `retention` | Daily job: expired traces, deleted projects, dead sessions | `core`, `auth`, `projects`, `tracing` |
| `analytics` | Aggregations: overview, models, agents, workflows, costs, latency, errors. Their SQL over the telemetry tables lives in `tracing` | `core`, `auth`, `projects`, `tracing` |

Inside each module: `router.py` (HTTP only) → `service.py` (rules, transactions) → `repository.py` (SQL).
Pydantic v2 schemas live at the HTTP boundary; SQLAlchemy 2.x models stay inside repositories. Database access is async (`asyncpg`).

### 4.3 Dashboard

Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui, Recharts, TanStack Query.

```text
frontend/
  app/            routes: /login, /settings/*, /projects/[slug]/{overview,traces,traces/[traceId],models,agents,workflows};
                  the components and tests of a page live next to it
  components/     shared components and UI primitives
  lib/            API client (fetch wrapper with CSRF header), one file of types and hooks per resource, formatting
```

- All API calls go to the same origin (`/api/v1/...`); Next.js rewrites them to the backend over the internal Compose network.
- `proxy.ts` sends visitors without a session cookie to `/login`. The backend decides whether the session is valid: any `401`
  sends the user there too.
- Costs render with their source: calculated, provider-reported, `≈` estimated, or "unavailable" — never `$0` for unknown.

### 4.4 PostgreSQL

PostgreSQL 16. Schema and indexes: [DATA_MODEL.md](DATA_MODEL.md). Migrations with Alembic, run by the backend at start
(`QORVEXA_RUN_MIGRATIONS=true`, guarded by an advisory lock).

## 5. Runtime flows

### 5.1 Ingestion

![Span ingestion sequence](diagrams/ingestion-sequence.png)

> Interactive version: [`diagrams/ingestion-sequence.html`](diagrams/ingestion-sequence.html).

The step numbers below match the diagram.

**A · Inside your app (steps 1–2).** A span ends; the SDK builds the record and puts it on the bounded queue without
blocking. If the queue is full, the record is dropped and counted. Your code continues immediately.

**B · Sending a batch (steps 3–10).**

- **3** The worker thread sends up to `batch_size` records to `POST /api/v1/events/batch` with the project API key.
- **4–5** The backend resolves the key to a `project_id` (cached 60 s), applies size and rate limits, and validates each
  record. Invalid records are rejected individually; valid ones continue.
- **6–7** The cost engine prices each `llm` span with the pricing record in effect at the span's `start_time`.
- **8–9** One transaction inserts spans and events with `ON CONFLICT DO NOTHING` and adds only the **newly inserted**
  spans to their trace's totals.
- **10** The response reports `accepted`, `duplicates` and `rejected` with a reason per rejected record.

**C · Retry after a failure (steps 11–14).** On timeout, `429` or `5xx` the worker resends the same batch with backoff
and jitter. The records keep their `event_id`, so the database inserts nothing new, totals do not change, and the SDK
receives `202` with every record counted as a duplicate.

### 5.2 Reading data

The dashboard calls the Management & Analytics API with the admin session cookie. Every trace and analytics request
requires a `project_id` and a time range; the repository layer adds both to every query. Lists use cursor pagination.
Trace detail loads the trace row plus all its spans and events and builds the tree in the client.

### 5.3 Administration

1. First start: the backend container runs `qorvexa-admin bootstrap` after the migrations and before the server; it
   creates the admin from `QORVEXA_ADMIN_EMAIL` / `QORVEXA_ADMIN_PASSWORD` if none exists and stops the start when it
   cannot ([ADR 0006](adr/0006-authentication-realms.md)). The server process itself starts without a database.
2. The operator logs in, creates a project and an API key. The key is displayed once.
3. The operator copies the SDK snippet from Settings and sees the first trace arrive.

### 5.4 Retention

Once a day, the retention job takes an advisory lock and deletes, in batches, traces (with their spans and events) whose
start is older than the project's retention ([ADR 0010](adr/0010-postgres-only-analytics.md)). It also purges deleted
projects and removes sessions that are no longer valid. The first run is one minute after the backend starts.

## 6. Deployment

```text
docker compose up -d

  ┌──────────── host ─────────────────────────────────────────────┐
  │  frontend :3000  ──/api/*──▶  backend :8000  ──▶  postgres    │
  │        ▲                           ▲               (volume)   │
  └────────┼───────────────────────────┼──────────────────────────┘
       operator                  instrumented apps
       (browser)                 (SDK → :8000)
```

| Service | Image | Port | Notes |
|---|---|---|---|
| `postgres` | `postgres:16-alpine` | internal only | Named volume `qorvexa_pgdata`; health check `pg_isready` |
| `backend` | `ghcr.io/franco-124/qorvexa-backend` | `8000` | Runs migrations, then Uvicorn; health `GET /health` |
| `frontend` | `ghcr.io/franco-124/qorvexa-frontend` | `3000` | Waits for a healthy backend |

- Defaults bind ports to `127.0.0.1`. Exposing Qorvexa to a network requires a reverse proxy with TLS (documented in `DEPLOYMENT.md`).
- Configuration is environment variables only, all prefixed `QORVEXA_`, documented in `.env.example`.
- No container calls the internet at runtime. The pricing catalog ships inside the backend image.

## 7. Cross-cutting concerns

### 7.1 Security

| Threat | Control |
|---|---|
| Writing into another project | `project_id` derived from the API key; client value ignored ([ADR 0003](adr/0003-identifiers-and-idempotency.md)) |
| Reading another project | Repository functions require `project_id`; tests assert isolation for every endpoint |
| Stolen database dump | API keys and session tokens stored as hashes; admin password with Argon2id |
| Exposed dashboard | Mandatory admin login; `HttpOnly` + `SameSite=Lax` cookie; CSRF header + `Origin` check |
| Injected scripts, clickjacking | Content Security Policy with a nonce for each page; no page can be in a frame |
| Oversized or flooding clients | Body limit (1 MiB), batch limit (500 records), per-key token bucket, per-field length limits |
| Secrets in logs | Log filter redacts `Authorization`, cookies and any `qvx_` token; payloads are never logged |

### 7.2 Privacy

Content capture is off and requires a double opt-in ([ADR 0008](adr/0008-content-capture-double-opt-in.md)).
The backend makes **no outbound network calls**: no telemetry, update checks or remote pricing.

### 7.3 Errors and logging

- One error shape for every endpoint: `{"error": {"code", "message", "details"}, "request_id"}`.
- Structured JSON logs with `request_id`, `project_id` and counts — never payloads or secrets.
- The SDK logs on the `qorvexa` logger at `WARNING` or below and exposes counters through `client.stats()`.

### 7.4 Reliability semantics

| Property | Guarantee |
|---|---|
| Delivery | **Best-effort.** Records can be lost on queue overflow, hard process kill, or backend outages longer than the retry budget. |
| Duplicates | Never stored twice: idempotent on `(project_id, event_id)`. |
| Ordering | Not required. Children may arrive before parents; traces are assembled from whatever has arrived. |
| Exactly-once | **Not claimed.** |
| Application safety | SDK failures never raise into application code and never block it. |

The [reliability suite](../reliability/README.md) checks these guarantees with the real SDK, backend and database.

## 8. Performance budgets (MVP targets)

| Area | Target | How it is measured |
|---|---|---|
| SDK overhead per span | < 50 µs on the calling thread | Micro-benchmark: `sdk/python/tests/test_overhead.py`. Measured: 14-43 µs on current server CPUs, and 32-60 µs on an EPYC 7763, the oldest one of GitHub |
| SDK memory | Bounded by `max_queue_size` records | Queue saturation test: `sdk/python/tests/test_failure_isolation.py` |
| Ingestion | ≥ 1 000 spans/s on a 2-vCPU host | `benchmarks/run.py`. Measured: 5,526 spans/s ([BENCHMARKS.md](BENCHMARKS.md)) |
| Dashboard queries | P95 < 1 s for 24 h on 1 M spans | `benchmarks/run.py`. Measured: 778 ms the slowest ([BENCHMARKS.md](BENCHMARKS.md)) |

## 9. Extension points

| Future capability | Where it plugs in |
|---|---|
| New LLM provider | `sdk/python/qorvexa/providers/<name>.py` + catalog entries; event schema unchanged |
| Framework integrations (LangGraph, CrewAI…) | Separate optional modules that create spans with the public SDK API |
| TypeScript SDK | Same wire format (`API_CONTRACTS.md`), same IDs |
| OpenTelemetry | IDs already W3C/OTel compatible; add an OTLP receiver that maps spans to the same ingestion service |
| New pricing dimensions (audio, images, batch) | New nullable usage fields + price columns; `cost_method` version bump |
| In-progress traces | New `event_type` behind `schema_version` ([ADR 0002](adr/0002-span-centric-event-model.md)) |
| Multi-user, RBAC | `users` table already separate from sessions; add roles and memberships |
| Cloud | Same SDK, API and cost engine; workspaces become tenants ([ADR 0007](adr/0007-implicit-default-workspace.md)) |
| Rollups / columnar storage | Behind the `analytics` repository; API unchanged ([ADR 0010](adr/0010-postgres-only-analytics.md)) |

## 10. Versioning and compatibility

- One version for the whole repository during `0.x` (`v0.1.0` tags SDK, images and docs together).
- The wire format carries `schema_version: 1`. The backend accepts every schema version it has released; the SDK sends one.
- REST API under `/api/v1`. Breaking changes go to `/api/v2`; within `v1` only additive changes.
- Database migrations are forward-only and run automatically; downgrades are not supported (back up before upgrading).

## 11. Corrections to the master spec

Phase 0 found these gaps or inconsistencies in MASTER_SPEC v1.1. Each one is resolved by an ADR, all accepted on 2026-12-15.

| Spec | Issue | Resolution |
|---|---|---|
| §7.3 | Start/complete event pairs plus separate `llm_call` cause double writes and double counting | Span-centric model, LLM call = `kind: llm` span ([0002](adr/0002-span-centric-event-model.md)) |
| §7.1 | `project_id` in the payload allows cross-project writes | Derived from the API key ([0003](adr/0003-identifiers-and-idempotency.md)) |
| §7.1 | UUID trace/span IDs are not OpenTelemetry compatible | W3C hex IDs ([0003](adr/0003-identifiers-and-idempotency.md)) |
| §8.3 | Cached token semantics differ between providers | Normalized usage with subsets ([0004](adr/0004-cost-accounting.md)) |
| §9.6 | Rule for trace totals undefined | Only `llm` spans carry cost; incremental totals ([0005](adr/0005-trace-aggregation.md)) |
| §9.3, §18 | No authentication for dashboard and management API | Single admin with session ([0006](adr/0006-authentication-realms.md)) |
| §9.6 | Workspaces in the model but no behavior | Implicit default workspace ([0007](adr/0007-implicit-default-workspace.md)) |
| §8.2 | No way to add prices for new models | Admin `POST /api/v1/pricing`, append-only ([0004](adr/0004-cost-accounting.md)) |
