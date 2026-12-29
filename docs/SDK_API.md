# Qorvexa Python SDK — Public API

- **Status:** Accepted (Phase 0, 2026-12-15)
- **Package:** `qorvexa` on PyPI · Python 3.10+ · one runtime dependency (`httpx`)
- **Related:** [EVENT_SCHEMA.md](EVENT_SCHEMA.md) · [ADR 0009](adr/0009-sdk-transport.md) · [ARCHITECTURE.md §4.1](ARCHITECTURE.md#41-sdk)

This is the API developers will write against. Everything not listed here is private and may change.

## 1. Quickstart

```python
from openai import OpenAI
from qorvexa import Client, instrument_openai

qx = Client(api_key="qvx_...", endpoint="http://localhost:8000")
openai = instrument_openai(OpenAI(), qx)

with qx.trace("customer-support-agent", agent="support-agent"):
    with qx.span("retrieve-context", kind="retrieval"):
        docs = search(question)
    answer = openai.chat.completions.create(model="gpt-5.4-mini", messages=build(question, docs))
```

The OpenAI call becomes an `llm` span, child of the trace, with tokens, latency and cost.

## 2. `Client`

```python
Client(
    api_key: str | None = None,          # QORVEXA_API_KEY
    endpoint: str | None = None,         # QORVEXA_ENDPOINT, default "http://localhost:8000"
    *,
    enabled: bool | None = None,         # QORVEXA_ENABLED, default True
    environment: str | None = None,      # QORVEXA_ENVIRONMENT, e.g. "production"
    capture_content: bool | None = None, # QORVEXA_CAPTURE_CONTENT, default False
    flush_interval: float | None = None, # QORVEXA_FLUSH_INTERVAL, default 5.0 seconds, > 0
    batch_size: int | None = None,       # QORVEXA_BATCH_SIZE, default 100, 1-500
    max_queue_size: int | None = None,   # QORVEXA_MAX_QUEUE_SIZE, default 10_000, >= 1
    timeout: float | None = None,        # QORVEXA_TIMEOUT, default 5.0 seconds per HTTP request, > 0
    max_retries: int | None = None,      # QORVEXA_MAX_RETRIES, default 3, >= 0
)
```

- Explicit arguments override environment variables; environment variables override defaults.
- An argument of `None` means "not given". Empty or blank environment variables count as unset.
- Boolean variables accept `true`/`false`, `1`/`0`, `yes`/`no`, `on`/`off` (case-insensitive). `endpoint` must be an
  `http://` or `https://` URL with a host; a trailing `/` is removed. Resolved values are available as `client.settings`.
- Invalid configuration (for example `batch_size=0`) raises `qorvexa.ConfigurationError` **at construction** — the only
  exception the SDK ever raises, so misconfiguration is visible during startup instead of silently losing data.
- An `api_key` with spaces, line breaks or characters outside ASCII is invalid configuration too.
- Missing `api_key` with `enabled=True` logs one warning and disables the client.
- Create **one client per process** and reuse it. Each client owns one background thread ([ADR 0009](adr/0009-sdk-transport.md)).

| Method | Returns | Purpose |
|---|---|---|
| `trace(name, **attrs)` | context manager | Start a new trace (root span, `kind="trace"`) |
| `span(name, kind="custom", **attrs)` | context manager / decorator | Start a child span of the current span |
| `capture(name, attributes=None)` | `None` | Record a point-in-time event in the current span |
| `current_span()` | `Span \| None` | The active span in this context |
| `flush(timeout=5.0)` | `bool` | Block until queued records are sent; `False` on timeout |
| `close(timeout=5.0)` | `None` | Flush and stop the worker. Also runs at interpreter exit. |
| `stats()` | `ClientStats` | Counters: `queued`, `sent`, `dropped_queue_full`, `dropped_after_retries`, `rejected` |

## 3. Traces and spans

### 3.1 `trace()`

```python
with qx.trace(
    "customer-support-agent",
    agent="support-agent",        # inherited by all child spans
    workflow="customer-support",  # inherited by all child spans
    metadata={"customer_tier": "gold"},
) as t:
    ...
```

- Always starts a **new** trace with a new `trace_id`, even inside another trace (useful for background jobs).
- `async with qx.trace(...)` works identically.

### 3.2 `span()`

```python
with qx.span("rank-results", kind="tool", metadata={"k": 5}) as s:
    ranked = rank(results)
    s.set_metadata(returned=len(ranked))

@qx.span("generate-response", kind="agent")
async def generate_response(context): ...
```

- `kind`: `agent`, `workflow`, `llm`, `tool`, `retrieval`, `custom` (default).
- Accepts `agent=`, `workflow=`, `metadata=`. `agent` and `workflow` override the inherited values for this span and its children.
- Works as a sync or async context manager and as a decorator for sync and async functions.
- Called with no active trace, it starts a new trace and becomes its root.

### 3.3 `Span` handle

| Method | Purpose |
|---|---|
| `set_metadata(**values)` | Add metadata (string, number, boolean or `None` values) |
| `set_llm(provider, model)` | Mark the span as an LLM call; only valid for `kind="llm"`. A `kind="llm"` span that ends without it is sent as `kind="custom"` (with a warning), since the wire format requires provider and model |
| `set_usage(input_tokens=None, output_tokens=None, cached_input_tokens=None, cache_write_input_tokens=None, reasoning_tokens=None)` | Normalized usage for manual LLM instrumentation; unknown values stay `None` |
| `set_reported_cost(amount, currency="USD")` | Cost reported by the provider |
| `set_content(input=None, output=None)` | Content; ignored unless `capture_content=True` |
| `set_error(exc_or_type, message=None)` | Mark as error without raising |
| `span_id`, `trace_id` | Read-only IDs, for log correlation |

Calling a method that does not apply (for example `set_usage` on a `tool` span) logs a warning and is ignored.

To record a provider's raw usage report by hand, normalize it first with `qorvexa.usage`:
`openai_usage(raw)` (Chat Completions and Responses) and `anthropic_usage(raw)` (Messages) accept the provider SDK's
`usage` object or a plain dict and return a `Usage` (or `None` when nothing is reported), following
[EVENT_SCHEMA.md §2.3](EVENT_SCHEMA.md#23-provider-normalization). Then call
`span.set_usage(**dataclasses.asdict(usage))`.

### 3.4 Errors in your code

An exception leaving a span marks it `status="error"` with `error.type` (exception class) and a truncated message, then
**re-raises the same exception unchanged**. The SDK never swallows or wraps application exceptions.

## 4. Automatic instrumentation

```python
from anthropic import Anthropic, AsyncAnthropic
from qorvexa import instrument_anthropic, instrument_openai

anthropic = instrument_anthropic(Anthropic(), qx)
async_anthropic = instrument_anthropic(AsyncAnthropic(), qx)
```

| Function | Instruments |
|---|---|
| `instrument_openai(client, qx)` | `chat.completions.create`, `responses.create` on `OpenAI` / `AsyncOpenAI`, streaming included |
| `instrument_anthropic(client, qx)` | `messages.create` and `messages.stream` on `Anthropic` / `AsyncAnthropic` |

- Instruments **that client instance only** and returns it. Global modules and other instances are untouched.
- Each call becomes a `kind="llm"` span named `<provider>.<method>`, child of the current span, with provider, the model
  reported in the response, normalized usage ([EVENT_SCHEMA.md §2.3](EVENT_SCHEMA.md#23-provider-normalization)), latency and status.
- The provider's return value is passed through untouched; streams are wrapped in a pass-through iterator and the span ends when the stream is exhausted or closed.
- Request arguments are **never modified**. If a stream does not report usage (OpenAI without
  `stream_options={"include_usage": True}`), usage is recorded as unknown and cost as unavailable.
- Content (messages, outputs) is attached only with `capture_content=True`. OpenAI Chat Completions record the
  request `messages` and the returned messages (a stream records the joined text of each choice); the Responses
  API records `input` (with `instructions`, when given) and the `output` items. Values that are not JSON, such
  as generators or files, are recorded as a `"<type>"` placeholder and never read. Anthropic Messages record
  `messages` (with `system`, when given) and the returned content blocks; a stream records the joined text of
  each block.
- Supported provider SDK versions are pinned in tests; an unsupported version logs a warning and leaves the client uninstrumented.
  Supported today: `openai>=3.0,<4` and `anthropic>=2.0,<3`.
- A stream's span ends when the stream is exhausted, closed or left through `with`; a stream abandoned
  without closing it is never recorded. When it is closed before its end, the output tokens are unknown and the cost
  is unavailable. Anthropic's `messages.stream()` records its span over the `with` block and
  reads the message received so far when the block exits; an exception raised by your own code inside the block does
  not mark the span as failed.

## 5. Events

```python
qx.capture("cache.miss", {"key_prefix": "faq"})
```

Attached to the current span and trace. Outside any trace it is dropped with a debug log.

## 6. Context propagation

| Situation | Behavior |
|---|---|
| `await`, `asyncio.gather`, `asyncio.create_task` | Automatic (`contextvars`) |
| `ThreadPoolExecutor`, `threading.Thread` | Wrap the callable: `executor.submit(qorvexa.wrap_context(fn), *args)` |
| Another process or service | Pass `span.traceparent()` and continue with `qx.trace(name, traceparent=value)` |
| `multiprocessing` / `os.fork` | The worker restarts in the child; context is not inherited |

## 7. Lifecycle

```python
qx.flush()   # e.g. at the end of a Lambda handler or a CLI command
qx.close()   # on shutdown; also registered with atexit
```

Short-lived processes should call `flush()` before exiting. Delivery is best-effort ([ARCHITECTURE.md §7.4](ARCHITECTURE.md#74-reliability-semantics)).

- The worker thread starts with the first record, so a client that never records starts no thread.
- A batch is sent when it holds `batch_size` records, `flush_interval` seconds after its first record, or at once
  while `flush()` or `close()` is waiting.
- `close()` waits up to `timeout` for queued records, then stops the worker; records emitted after `close()` are dropped.
  A batch still waiting to be retried when `close()` gives up is dropped and counted in `dropped_after_retries`.
- `stats()` returns a frozen snapshot of cumulative counts since the client was created (a forked child starts at zero).
  Every queued record ends in exactly one of `sent` (stored, duplicates included), `rejected` (refused by the backend:
  a `4xx` batch or a per-record validation error) or `dropped_after_retries`, unless it is still in flight;
  `dropped_queue_full` counts records that never entered the queue.

## 8. Failure behavior

| Situation | What the SDK does |
|---|---|
| Backend unreachable, timeout, `5xx` or `429` | Resends the batch up to `max_retries` times. The wait before retry `n` (from 0) is uniform in `[0, min(30 s, 0.5 s × 2ⁿ)]` (full jitter); a `Retry-After` in seconds is a minimum wait, capped at 60 s. Then drops the batch and counts it |
| `401` (bad or revoked key) | Logs an error once per minute, drops batches, keeps the application running |
| Other `4xx` | Logs the reason, drops the batch, no retry |
| Queue full | Drops the new record, counts it, warns at most once per minute |
| Any bug inside the SDK | Caught and logged on the `qorvexa` logger; never raised into application code |
| `enabled=False` | Every API is a no-op; no thread, no network |

## 9. Testing your instrumentation

```python
from qorvexa.testing import RecordingClient

def test_agent_emits_llm_span():
    qx = RecordingClient()               # same API as Client, keeps records in memory, no network
    run_agent(qx)
    llm = [r for r in qx.records if r.get("kind") == "llm"]
    assert llm and llm[0]["llm"]["usage"]["input_tokens"] is not None
```

`RecordingClient(enabled=True, environment=None, capture_content=False)` needs no API key, starts no thread and ignores
`QORVEXA_*` variables for `enabled`. `records` holds span and event records, as sent on the wire, in the order they
finished; `clear()` empties it.

## 10. Logging

The SDK logs on the `qorvexa` logger and never configures handlers. Without a logging configuration, Python writes its
warnings and errors to `stderr`, so a wrong key or an unreachable backend is visible. To silence them, use
`logging.getLogger("qorvexa").setLevel(logging.CRITICAL)`. It never logs API keys, prompts, completions or metadata values.
