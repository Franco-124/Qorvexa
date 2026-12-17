"""qorvexa.testing.RecordingClient: the Client API with records kept in memory (SDK_API §9)."""

import threading

import pytest

from qorvexa import Client
from qorvexa.testing import RecordingClient


def test_records_spans_and_events_without_api_key_or_network() -> None:
    qx = RecordingClient(environment="test")

    with qx.trace("run", agent="support"), qx.span("call", kind="llm") as span:
        span.set_llm("OpenAI", "gpt-4o-mini")
        span.set_usage(input_tokens=12, output_tokens=3)
        qx.capture("cache.miss")

    llm = [r for r in qx.records if r.get("kind") == "llm"]
    assert llm[0]["llm"]["usage"]["input_tokens"] == 12  # type: ignore[index]
    assert [r["event_type"] for r in qx.records] == ["event", "span", "span"]
    assert qx.records[1]["environment"] == "test"
    assert isinstance(qx, Client)
    assert qx.enabled


def test_starts_no_delivery_thread_and_lifecycle_calls_are_noops() -> None:
    threads_before = threading.active_count()
    qx = RecordingClient()

    with qx.trace("run"):
        pass

    assert threading.active_count() == threads_before
    assert qx.flush() is True
    qx.close()
    assert qx.stats().sent == 0


def test_ignores_ambient_environment_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_ENABLED", "false")
    qx = RecordingClient()

    with qx.trace("run"):
        pass

    assert len(qx.records) == 1


def test_disabled_recording_client_records_nothing() -> None:
    qx = RecordingClient(enabled=False)

    with qx.trace("run"):
        pass

    assert qx.records == []


def test_clear_removes_recorded_records() -> None:
    qx = RecordingClient()
    with qx.trace("run"):
        pass

    qx.clear()

    assert qx.records == []
