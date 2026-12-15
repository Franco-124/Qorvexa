# 0001. Modular monolith in a monorepo

- **Status:** Accepted (2026-12-15)
- **Date:** 2026-12-15
- **Spec:** §4.1, §4.4, §5

## Context

The MVP must be installable with Docker Compose in under five minutes, run without Redis, Kafka, ClickHouse or
Kubernetes, and stay ready for a future Cloud deployment. Three deliverables evolve together: the Python SDK, the
backend and the dashboard, bound by one event schema and one API contract.

## Decision

- One repository with `sdk/python/`, `backend/`, `frontend/`, `docker/`, `examples/` and `docs/`.
- The backend is **one FastAPI process** organized in modules with explicit boundaries:
  `auth`, `projects`, `ingestion`, `tracing`, `pricing`, `analytics`, plus a shared `core` (config, database, logging, errors).
- Each module owns its router, schemas, service and repository. Modules call each other only through service
  functions, never through another module's tables or ORM models.
- The cost engine (`pricing`) is a pure-Python package with no I/O so it can be reused by a future Cloud service and tested in isolation.
- Three containers: `backend`, `frontend`, `postgres`. Database migrations run from the backend image.
- Python packages are managed with `uv`; the dashboard with `pnpm`.

## Consequences

- One deployable backend, one database, one migration history: simple to install, back up and debug.
- Module boundaries keep a later extraction possible (for example, ingestion as its own service) without rewriting logic.
- SDK, API and schema changes land in one PR and are tested together.

## Alternatives considered

- **Microservices** (ingestion, query, pricing): rejected by §4.4; adds network hops and operational cost with no measured need.
- **Separate repositories** per component: contract drift between SDK and backend becomes likely; harder cross-cutting PRs.
