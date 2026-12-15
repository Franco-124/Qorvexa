# 0010. Analytics and retention on PostgreSQL only

- **Status:** Accepted (2026-12-15)
- **Date:** 2026-12-15
- **Spec:** §4.4, §9.4, §12.2

## Context

The MVP forbids mandatory Redis, Kafka or ClickHouse. The dashboard needs totals, time series and latency percentiles
filtered by project, time, provider, model, agent and workflow.

## Decision

- Analytics run as SQL aggregates directly on `spans` and `traces` with composite indexes led by `project_id` and `start_time`.
- Percentiles use `percentile_cont`; time buckets use `date_bin` with an interval chosen from the time range.
- Every analytics query requires a project and a time range (default: last 24 h, maximum 90 days) and runs under a
  `statement_timeout` (default 10 s).
- No rollup tables in the MVP. ADR to revisit when a project exceeds roughly 10 million spans or P95 query time exceeds 2 s.
- **Rate limiting** and **API key lookup caching** are in-process (token bucket per key, LRU with 60 s TTL).
  Documented as per-instance; multiple replicas multiply the effective limit.
- **Retention:** a daily in-process job deletes traces, spans and events older than the project's retention
  (default `QORVEXA_RETENTION_DAYS=30`, `0` = keep forever) in batches of 5 000, holding a PostgreSQL advisory lock so only one replica runs it.

## Consequences

- One stateful dependency to install, back up and monitor.
- Analytics cost grows with data volume; retention and indexes keep it bounded for the MVP target.
- Moving to rollups or a columnar store later does not change the API contracts.

## Alternatives considered

- **Pre-aggregated rollup tables now:** premature; adds write amplification and correctness risk.
- **TimescaleDB / ClickHouse:** extra dependency forbidden for the MVP.
- **Redis for rate limiting:** forbidden as mandatory dependency.
