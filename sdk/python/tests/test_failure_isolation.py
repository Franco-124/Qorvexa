"""Telemetry failure isolation (MASTER_SPEC §19, ADR 0009): the application never notices.

Each test drives the public :class:`Client` with its real transport against a failing backend,
or with an SDK internal forced to fail, and checks that application results, application
exceptions and the calling thread's timing are unaffected.
"""

import time

import pytest

import qorvexa.client
import qorvexa.tracing
from conftest import FakeIngest
from qorvexa import Client
from qorvexa.transport import Transport

SPANS = 50


class AppError(Exception):
    """An exception raised by application code, which must reach the caller unchanged."""


def run_instrumented_app(client: Client) -> int:
    """A small instrumented workload: decorated function, nested spans and captured events."""

    @client.span("step", "tool")
    def step(n: int) -> int:
        client.capture("progress", {"n": n})
        return n * 2

    with client.trace("job"):
        return sum(step(n) for n in range(SPANS))


def test_backend_down_keeps_results_and_counts_every_record(unreachable_endpoint: str) -> None:
    client = Client(api_key="qvx_test", endpoint=unreachable_endpoint, timeout=0.5, max_retries=1)

    result = run_instrumented_app(client)
    error = AppError("boom")
    with pytest.raises(AppError) as raised, client.span("failing"):
        raise error

    assert result == sum(n * 2 for n in range(SPANS))
    assert raised.value is error
    assert client.flush(timeout=10) is True
    client.close()
    stats = client.stats()
    assert stats.sent == 0
    assert stats.queued == stats.dropped_after_retries == 2 * SPANS + 2  # spans, events, root


def test_hanging_backend_never_blocks_the_calling_thread(fake_ingest: FakeIngest) -> None:
    fake_ingest.delay = 1.5
    client = Client(api_key="qvx_test", endpoint=fake_ingest.url, timeout=1.0, batch_size=1)

    started = time.perf_counter()
    run_instrumented_app(client)
    app_elapsed = time.perf_counter() - started
    started = time.perf_counter()
    flushed = client.flush(timeout=0.2)
    client.close(timeout=0.2)
    shutdown_elapsed = time.perf_counter() - started

    assert app_elapsed < 0.5  # the network wait happens on the worker thread only
    assert flushed is False
    assert shutdown_elapsed < 1.0  # flush and close honor their timeouts


def test_slow_backend_bounds_memory_by_dropping_new_records(fake_ingest: FakeIngest) -> None:
    fake_ingest.delay = 1.0
    client = Client(
        api_key="qvx_test",
        endpoint=fake_ingest.url,
        timeout=5.0,
        batch_size=5,
        max_queue_size=10,
    )

    run_instrumented_app(client)
    client.close(timeout=0.2)

    stats = client.stats()
    assert stats.queued + stats.dropped_queue_full == 2 * SPANS + 1
    assert stats.queued <= 5 + 10 + 5  # in flight, queued, and refilled while the batch was sent
    assert stats.dropped_queue_full >= 2 * SPANS + 1 - 20


def test_failing_record_serialization_never_reaches_the_application(
    monkeypatch: pytest.MonkeyPatch, unreachable_endpoint: str, caplog: pytest.LogCaptureFixture
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise RuntimeError("internal failure")

    monkeypatch.setattr(qorvexa.client, "span_record", fail)
    monkeypatch.setattr(qorvexa.client, "event_record", fail)
    client = Client(api_key="qvx_test", endpoint=unreachable_endpoint, max_retries=0)

    result = run_instrumented_app(client)
    error = AppError("boom")
    with pytest.raises(AppError) as raised, client.span("failing"):
        raise error
    client.close(timeout=1)

    assert result == sum(n * 2 for n in range(SPANS))
    assert raised.value is error
    assert client.stats().queued == 0
    assert "internal failure" not in caplog.text  # SDK logs never echo internal error details


def test_failing_span_start_still_runs_the_application(
    monkeypatch: pytest.MonkeyPatch, unreachable_endpoint: str
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise RuntimeError("internal failure")

    monkeypatch.setattr(qorvexa.tracing, "start_span", fail)
    client = Client(api_key="qvx_test", endpoint=unreachable_endpoint, max_retries=0)

    result = run_instrumented_app(client)
    client.close(timeout=1)

    assert result == sum(n * 2 for n in range(SPANS))
    assert client.stats().queued == SPANS  # only the captured events, which need no new span


def test_failing_transport_flush_and_close_return_quietly(
    monkeypatch: pytest.MonkeyPatch, unreachable_endpoint: str
) -> None:
    def fail(self: Transport, timeout: float) -> bool:
        raise RuntimeError("internal failure")

    monkeypatch.setattr(Transport, "flush", fail)
    monkeypatch.setattr(Transport, "close", fail)
    client = Client(api_key="qvx_test", endpoint=unreachable_endpoint, max_retries=0)
    run_instrumented_app(client)

    assert client.flush(timeout=1) is False
    client.close(timeout=1)
    monkeypatch.undo()
    client.close(timeout=1)  # stop the real worker so it does not outlive the test
