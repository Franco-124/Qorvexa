# CLAUDE.md — Qorvexa

Instructions for Claude Code and other coding agents working in this repository.

## What this project is

Qorvexa is an open-source (Apache 2.0), **self-hosted** observability platform for LLM applications and AI agents:
cost, tokens, latency, errors and nested execution traces. Python SDK → FastAPI backend → PostgreSQL → Next.js dashboard,
deployed with Docker Compose.

## Sources of truth (read before deciding anything)

1. [`docs/MASTER_SPEC.md`](docs/MASTER_SPEC.md) — authoritative product and technical specification.
2. [`docs/adr/`](docs/adr/) — accepted decisions. They refine the spec and explicitly flag where they correct it.
3. `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md`, `docs/API_CONTRACTS.md`, `docs/SDK_API.md`, `docs/IMPLEMENTATION_PLAN.md` — the Phase 0 design.

If code, docs and spec disagree, stop and point out the conflict. Changing a decision requires a new ADR, never a silent edit.

## Current phase

**Phase 6 (v0.1.0 release).** The MVP is built and `0.1.0rc1` is published (2027-01-02). What is left: the usability test with
3 developers (#52) and the stable release (#63). The decisions of Phase 0 are in `docs/IMPLEMENTATION_PLAN.md` §9. Work only on
issues from the current milestones, one work unit per PR.

## Non-negotiable rules

- **Self-hosted first.** No SaaS dependency, billing, mandatory account, license check, remote config or telemetry to the maintainers.
- **No new infrastructure.** No Redis, Kafka, ClickHouse, Kubernetes or microservices in the MVP. PostgreSQL is the only stateful dependency.
- **Unknown is not zero.** Missing token usage stays `null`; a cost that cannot be calculated is `unavailable`, never `0`.
- **Historical costs never change.** Pricing records are append-only; costs are calculated once, at ingest.
- **No double counting.** Only spans with `kind = llm` carry usage and cost (ADR 0005).
- **Telemetry never breaks the app.** SDK errors are caught and logged on the `qorvexa` logger; nothing is raised into user code.
- **Privacy by default.** Prompts and completions are stored only with SDK opt-in **and** project opt-in (ADR 0008).
- **Project isolation.** `project_id` comes from the API key or the admin's selected project, never from an ingestion payload. Every data query is scoped by project.
- **Secrets.** API keys and session tokens are stored hashed, shown once, never logged. No real credentials in the repository.

## Repository layout

```text
sdk/python/     Python SDK (package `qorvexa`)
backend/        FastAPI modular monolith: auth, projects, ingestion, tracing, pricing, analytics, core
frontend/       Next.js dashboard
docker/         Dockerfiles and Compose assets
examples/       Runnable examples (OpenAI, Anthropic, custom and multi-agent)
docs/           Spec, design documents, ADRs, diagrams
assets/brand/   Logo and brand guide
```

Backend modules talk to each other only through service functions, never through another module's tables or models.
`backend/app/pricing` (cost engine) stays pure: no I/O, no framework imports.

## Commands

Components are added during Phases 1–4; each one documents its commands in its own README. Expected commands:

| Area | Command |
|---|---|
| SDK | `cd sdk/python && uv run pytest && uv run ruff check . && uv run mypy src` |
| Backend | `cd backend && uv run pytest && uv run ruff check . && uv run mypy app` |
| Migrations | `cd backend && uv run alembic upgrade head` |
| Dashboard | `cd frontend && pnpm lint && pnpm typecheck && pnpm test` |
| Platform | `docker compose up -d` |
| Docs | `npx markdownlint-cli2 "**/*.md"` |

Never claim a change works without running the relevant command and reading its output.

## Engineering standards

- Python: type hints everywhere, Pydantic v2 at boundaries, dataclasses for internal values, `pathlib`, async for I/O in the backend.
- Functions under ~50 lines, files under ~800 lines, no deep nesting, immutable updates.
- Tests first for behavior changes; cover failure paths (backend down, duplicates, unknown model, malformed payload, queue overflow).
- Validate all external input at the boundary; error responses never leak secrets or internals.
- No `print`/`console.log` in shipped code; use structured logging with identifiers, not payloads.

## Git and pull requests

- Conventional Commits: `feat(sdk): ...`, `fix(backend): ...`, `docs(adr): ...`. No AI attribution lines.
- Branch from `main`; never push directly to `main`.
- Pull requests stay **≤ 400 changed lines**; larger work is split into stacked PRs that land on `main` in order,
  each with the Chain Context table from the PR template.
- Update docs and API contracts in the same PR as the behavior they describe.

## Diagrams

Diagrams are authored as Archify JSON in `docs/diagrams/src/`, rendered to interactive HTML in `docs/diagrams/`, and
exported to PNG for embedding in Markdown. Edit the JSON, never the HTML or PNG. When a module, flow or table changes,
update its diagram in the same PR.

## Brand

Logo and palette: [`assets/brand/README.md`](assets/brand/README.md). Dark-first UI, accent `#A78BFA`.
No robots, brains, neural networks or circuit imagery.
