# Benchmarks

The targets are in [ARCHITECTURE §8](ARCHITECTURE.md#8-performance-budgets-mvp-targets). All of them are met.

## Platform

- **Date and version:** 2026-12-29, `main` after the fix of the query plans that these benchmarks led to.
- **Host:** Docker on an Apple M5. PostgreSQL and the backend share two of its CPUs. They are faster than the ones of a typical
  cloud host, so expect higher times there.
- **Data of the queries:** 1,000,000 spans of the last 24 hours in one project: 100,000 traces with ten spans, 400,000 LLM calls,
  12 models, 20 agents and 8 workflows. Each request runs 30 times, one after another, without the dashboard.

| Measure | Target | Result |
|---|---|---|
| Ingestion, 4 clients, 100 spans in each request | ≥ 1,000 spans/s | 5,526 spans/s |
| One of those requests, P95 | — | 159 ms |
| `GET /analytics/overview`, P95 | < 1 s | 778 ms |
| `GET /analytics/models`, P95 | < 1 s | 330 ms |
| `GET /analytics/agents`, P95 | < 1 s | 465 ms |
| `GET /analytics/workflows`, P95 | < 1 s | 607 ms |
| `GET /analytics/costs`, P95 | < 1 s | 248 ms |
| `GET /analytics/latency`, P95 | < 1 s | 256 ms |
| `GET /analytics/errors`, P95 | < 1 s | 270 ms |
| `GET /traces`, P95 | < 1 s | 11 ms |
| `GET /traces`, with a status and an agent, P95 | < 1 s | 24 ms |
| `GET /traces/{trace_id}`, P95 | < 1 s | 4 ms |
| `GET /traces/{trace_id}/spans`, P95 | < 1 s | 6 ms |

The analytics read every LLM call of the period, so their time grows with it. With more than about 10 million spans in a
project, [ADR 0010](adr/0010-postgres-only-analytics.md) plans rollup tables.

## SDK

A span costs from 14 to 43 µs of CPU in the calling thread on current server CPUs, and from 32 to 60 µs on an EPYC 7763. The
target is under 50 µs. `sdk/python/tests/test_overhead.py` measures it.

## Run them

With Docker and [uv](https://docs.astral.sh/uv/), from the root of the repository. It takes about three minutes, on a separate
installation that the script removes, and fails when a target is not met:

```bash
docker/test-compose.sh uv run --project e2e python benchmarks/run.py
```
