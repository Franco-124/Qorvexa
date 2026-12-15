# Qorvexa Implementation Plan — MVP to v0.1.0

- **Status:** Accepted (Phase 0, 2026-12-15)
- **Source:** [MASTER_SPEC.md §18–§19](MASTER_SPEC.md#18-implementation-roadmap) · [ARCHITECTURE.md](ARCHITECTURE.md)
- **Tracking:** one GitHub milestone per phase, one issue per work unit (IDs below), one PR per work unit

## 1. How work is organized

- A **work unit** is one deliverable, reviewable in under an hour, around **≤ 400 changed lines** including tests.
- Each unit lists its dependencies; units without a dependency between them can run in parallel.
- Each unit is done when: tests for the new behavior pass in CI, lint and type checks pass, docs touched by the change are updated.
- Every phase ends with a **phase gate**: a short checklist verified before the next phase starts.

```text
Phase 0  Design ──▶ Phase 1  SDK ──────────────┐
                └─▶ Phase 2  Backend ──▶ Phase 3  Dashboard ──▶ Phase 4  Packaging ──▶ Phase 5  Hardening ──▶ Phase 6  v0.1.0
```

Phases 1 and 2 run in parallel: both build against the contracts in [EVENT_SCHEMA.md](EVENT_SCHEMA.md) and [API_CONTRACTS.md](API_CONTRACTS.md).

## 2. Phase 0 — Architecture and contracts

| ID | Work unit | Output |
|---|---|---|
| P0-1 | Repository foundation | README, LICENSE, CONTRIBUTING, SECURITY, templates, docs CI |
| P0-2 | Architecture decision records | `docs/adr/0001–0010` |
| P0-3 | Architecture | `docs/ARCHITECTURE.md` + diagrams |
| P0-4 | Data model | `docs/DATA_MODEL.md` + ERD |
| P0-5 | API contracts | `docs/API_CONTRACTS.md` |
| P0-6 | Event schema | `docs/EVENT_SCHEMA.md` |
| P0-7 | SDK public API | `docs/SDK_API.md` |
| P0-8 | Implementation plan | this document |

**Gate:** ADRs accepted, decisions in [§9](#9-phase-0-decisions) recorded, GitHub milestones and issues created. ✅ Passed on 2026-12-15.

## 3. Phase 1 — Core SDK (`sdk/python`)

| ID | Work unit | Depends on | Acceptance |
|---|---|---|---|
| P1-1 | Package skeleton: `pyproject.toml` (uv), Ruff, mypy strict, pytest, CI workflow `sdk.yml` (Python 3.10–3.13) | P0 | CI green on an empty test |
| P1-2 | Configuration and `Client` lifecycle: arguments + `QORVEXA_*` env, validation, `enabled=False` no-op | P1-1 | Config precedence and validation tests |
| P1-3 | IDs and context: W3C trace/span IDs, UUIDv7, `contextvars` state, `wrap_context`, `traceparent` | P1-1 | Nested sync, async, `gather` and thread tests |
| P1-4 | Spans and traces: `trace()`, `span()` (context manager + decorator, sync + async), `Span` handle, exception capture and re-raise | P1-2, P1-3 | Parent/child, inheritance of agent/workflow, error status tests |
| P1-5 | Record serialization to wire format v1 + `capture()` events | P1-4 | Records validate against EVENT_SCHEMA examples |
| P1-6 | Transport: bounded queue, worker thread, batching, flush, close, atexit, fork safety | P1-5 | Queue overflow, flush timeout, shutdown tests |
| P1-7 | Retries: backoff + full jitter, `Retry-After`, retry policy per status, `stats()` | P1-6 | Fake server tests for 5xx, 429, 401, timeouts |
| P1-8 | Usage normalization module + `testing.RecordingClient` | P1-5 | Table tests for OpenAI and Anthropic usage shapes |
| P1-9 | OpenAI instrumentation: chat completions + responses, sync/async, streaming | P1-8 | Recorded-response fixtures; app behavior unchanged |
| P1-10 | Anthropic instrumentation: messages create + stream, sync/async | P1-8 | Recorded-response fixtures with cache usage |
| P1-11 | Telemetry failure isolation suite + overhead micro-benchmark | P1-7 | App keeps working with backend down; < 50 µs per span |

**Gate:** spec §19 SDK criteria pass locally against a fake ingestion server.

## 4. Phase 2 — Backend (`backend/`)

| ID | Work unit | Depends on | Acceptance |
|---|---|---|---|
| P2-1 | App skeleton: FastAPI, settings, structured logging, error model, request IDs, `/health`, CI `backend.yml` with PostgreSQL service | P0 | Health endpoints tested |
| P2-2 | Database layer + migration `0001_initial` (all tables, constraints, indexes, default workspace) | P2-1 | Upgrade-from-empty test; constraint tests |
| P2-3 | Admin auth: bootstrap, Argon2id, sessions, login rate limit, CSRF/Origin, `/auth/*` | P2-2 | Auth tests incl. expiry, revocation, wrong realm |
| P2-4 | Projects API | P2-3 | CRUD + soft delete + validation tests |
| P2-5 | API keys: generation, hashing, cache, revocation, `/keys` | P2-4 | Secret shown once; revoked key rejected |
| P2-6 | Cost engine (pure): normalized usage, price selection, calculation, precedence, reasons | P0 | Table tests incl. cached tokens, unknown model, missing dimension |
| P2-7 | Pricing registry: catalog JSON + loader, `GET/POST /pricing`, non-overlap | P2-2, P2-6 | Historical price selection; append-only tests |
| P2-8 | Ingestion validation: envelope + record models, limits, per-record rejection | P2-5 | EVENT_SCHEMA examples accepted; every rule rejected |
| P2-9 | Ingestion persistence: idempotent insert, trace totals, ordering, rate limit | P2-7, P2-8 | Duplicates, out-of-order, concurrent batch tests |
| P2-10 | Traces read API: list (filters, cursor), detail, spans | P2-9 | Project isolation test on every endpoint |
| P2-11 | Analytics: overview, costs, latency, errors | P2-9 | Seeded dataset with known expected values |
| P2-12 | Analytics: models, agents, workflows | P2-11 | Same |
| P2-13 | Retention job + project purge | P2-9 | Deletes only expired data; advisory lock test |
| P2-14 | OpenAPI ↔ API_CONTRACTS conformance check in CI; JSON Schema export of wire format | P2-10 | CI fails on divergence |

**Gate:** spec §19 Backend criteria pass; SDK from Phase 1 ingests into a real backend in an integration test.

## 5. Phase 3 — Dashboard (`frontend/`)

| ID | Work unit | Depends on | Acceptance |
|---|---|---|---|
| P3-1 | Next.js skeleton: TypeScript, Tailwind, shadcn/ui, design tokens from the brand guide, `/api` rewrite, CI `frontend.yml` | P0 | Lint, typecheck, Vitest green |
| P3-2 | Login, session middleware, logout, password change | P2-3, P3-1 | Redirect and error states tested |
| P3-3 | Project selector + Settings: projects, API keys (show once), SDK snippet, retention, content capture | P2-5, P3-2 | Key creation flow tested |
| P3-4 | Overview: KPI tiles, cost/tokens/requests charts, distributions, recent traces, filters | P2-11, P3-3 | Empty, loading, error, incomplete-cost states |
| P3-5 | Traces list: filters, sort, cursor pagination | P2-10, P3-3 | Filter and pagination tests |
| P3-6 | Trace detail: span tree + waterfall timeline, span panel, events, orphans | P3-5 | Tree built from out-of-order spans |
| P3-7 | Models, Agents, Workflows pages | P2-12, P3-4 | Table + chart per page |
| P3-8 | Pricing page in Settings: view catalog, add a price | P2-7, P3-3 | Append-only behavior visible |

**Gate:** spec §19 Dashboard criteria verified manually and by Playwright smoke tests.

## 6. Phase 4 — Self-hosted packaging

| ID | Work unit | Depends on | Acceptance |
|---|---|---|---|
| P4-1 | Backend Dockerfile (multi-stage, non-root, migrations at start) | P2 | Image < 250 MB, health check passes |
| P4-2 | Frontend Dockerfile (Next.js standalone, non-root) | P3 | Image builds and serves |
| P4-3 | `docker-compose.yml` + `.env.example` + localhost binding + volumes + health-based startup | P4-1, P4-2 | `docker compose up -d` from a clean clone works |
| P4-4 | `docs/DEPLOYMENT.md`: install, TLS reverse proxy, upgrades, backups and restore, troubleshooting | P4-3 | Backup/restore procedure executed once |
| P4-5 | Image publishing to GHCR and PyPI release workflow (trusted publishing), dry run | P4-3 | Pre-release published from a tag |

**Gate:** a person who did not build it installs from the README in under five minutes (timed).

## 7. Phase 5 — Integration and hardening

| ID | Work unit | Acceptance |
|---|---|---|
| P5-1 | End-to-end test in CI: compose up → create project and key → run example → trace visible via API and UI | Runs on every PR to `main` touching code |
| P5-2 | Reliability suite: backend down, DB down, timeouts, duplicates, malformed payloads, queue saturation, shutdown | All pass; app never fails |
| P5-3 | Cost accuracy suite: catalog prices vs. hand-calculated fixtures for each supported model | Exact decimal match |
| P5-4 | Security review: isolation, auth, CSRF, headers, secrets in logs, dependency audit | Findings fixed or tracked |
| P5-5 | Load and query benchmarks against the targets in ARCHITECTURE §8 | Results recorded in `docs/` |
| P5-6 | Usability test of the installation with 3 developers | Issues filed and fixed |

## 8. Phase 6 — Public v0.1.0

| ID | Work unit |
|---|---|
| P6-1 | Examples: `basic-openai`, `anthropic`, `custom-agent`, `multi-agent`, each runnable and tested in CI |
| P6-2 | Documentation set: Quickstart, SDK guide, OpenAI/Anthropic guides, manual and custom-agent instrumentation, PRIVACY.md, troubleshooting |
| P6-3 | README with screenshots and demo GIF, CHANGELOG, release notes |
| P6-4 | Tag `v0.1.0`: PyPI package, GHCR images, GitHub release |

**Gate (= spec §19):** every MVP acceptance criterion checked and linked to its evidence in the release notes.

## 9. Phase 0 decisions

Answered on 2026-12-15 by the project owner.

| # | Question | Decision |
|---|---|---|
| 1 | Accept the spec corrections in [ARCHITECTURE.md §11](ARCHITECTURE.md#11-corrections-to-the-master-spec)? | **Yes, all.** ADRs 0001–0010 are `Accepted`. |
| 2 | Default retention | **30 days** (`QORVEXA_RETENTION_DAYS=30`); per-project override, `0` keeps data forever. |
| 3 | Ingestion timestamp window | **Last 30 days / 10 minutes in the future**; outside → `timestamp_out_of_range`. |
| 4 | Bundled pricing catalog for v0.1.0 | **Current OpenAI and Anthropic text models**, with aliases for dated snapshots. Legacy models are added by the admin when needed. |

## 10. Risks

| Risk | Mitigation |
|---|---|
| Provider SDKs change response shapes | Recorded fixtures per supported version; instrumentation degrades to "usage unknown", never crashes |
| Pricing catalog goes stale | Admin can add prices; catalog updates ship as data-only releases; unknown models never show `$0` |
| PostgreSQL analytics slow on large projects | Indexes led by project and time, query timeouts, retention; rollups ready as a documented next step |
| Five-minute install target missed | Timed usability test is a Phase 4 gate, not an afterthought |
| Scope creep toward Cloud | Spec §2.2 exclusions enforced in review; new scope needs an ADR |
