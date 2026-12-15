# 0009. SDK transport: background worker with bounded queue

- **Status:** Accepted (2026-12-15)
- **Date:** 2026-12-15
- **Spec:** §6.6, §6.7, §12.1, §12.3

## Context

The SDK runs inside sync and async applications (scripts, FastAPI, Celery, notebooks). Telemetry must never block or
break the application, memory must be bounded, and delivery is best-effort.

## Decision

- Finished spans and events go into a `queue.Queue(maxsize=max_queue_size)` with a **non-blocking put**.
- One **daemon thread** per client drains the queue, batches up to `batch_size` records or `flush_interval` seconds,
  and sends them with a synchronous `httpx.Client` (`timeout` seconds).
- **Overflow:** the new record is dropped, a dropped counter increments, and a warning is logged at most once per minute.
- **Retries:** on network errors, `429` and `5xx`, with exponential backoff, full jitter and `Retry-After` honored, up to
  `max_retries`. `4xx` responses other than `429` are not retried (the batch is logged and dropped).
- `flush(timeout)` waits until the queue is empty or the timeout expires; `close()` flushes and stops the worker.
  An `atexit` hook calls `close()`. `os.register_at_fork` restarts the worker in child processes.
- Every exception inside the SDK is caught and logged on the `qorvexa` logger; nothing propagates to user code.
- `enabled=False` makes every API a no-op with no thread started.

## Consequences

- Works identically in sync and async code; no dependency on the application's event loop.
- Delivery is best-effort: data is lost on queue overflow, `SIGKILL`, or a backend outage longer than the retry budget.
  This is documented, and dropped counts are observable through `client.stats()`.
- One extra thread per client; the SDK should be used as a process-wide singleton.

## Alternatives considered

- **asyncio task on the application loop:** does not work in sync apps and dies with short-lived loops.
- **Blocking put / unbounded queue:** violates §12.1.
- **Drop-oldest on overflow:** keeps the newest data but makes losses harder to reason about; may be revisited.
