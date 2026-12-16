"""Client.capture(), Client.current_span() and records emitted by the client (SDK_API §2, §5)."""

import logging
import threading

import pytest

from qorvexa import Client
from qorvexa.context import wrap_context


class _Recording(Client):
    def __init__(self, *, enabled: bool = True) -> None:
        super().__init__(api_key="qvx_test", enabled=enabled, environment="production")
        self.records: list[dict[str, object]] = []

    def _emit(self, record: dict[str, object]) -> None:
        self.records.append(record)

    def of_type(self, event_type: str) -> list[dict[str, object]]:
        return [r for r in self.records if r["event_type"] == event_type]


def test_finished_spans_are_emitted_as_wire_records_with_environment() -> None:
    qx = _Recording()

    with qx.trace("run", agent="support"), qx.span("lookup", kind="tool"):
        pass

    lookup, run = qx.of_type("span")
    assert (lookup["name"], lookup["parent_span_id"]) == ("lookup", run["span_id"])
    assert (lookup["agent_name"], lookup["environment"]) == ("support", "production")


def test_capture_attaches_event_to_the_current_span() -> None:
    qx = _Recording()

    with qx.trace("run") as span:
        qx.capture("cache.miss", {"key_prefix": "faq"})

    (event,) = qx.of_type("event")
    assert (event["trace_id"], event["span_id"]) == (span.trace_id, span.span_id)
    assert (event["name"], event["attributes"]) == ("cache.miss", {"key_prefix": "faq"})


def test_capture_without_attributes_sends_empty_object() -> None:
    qx = _Recording()

    with qx.trace("run"):
        qx.capture("started")

    assert qx.of_type("event")[0]["attributes"] == {}


def test_capture_outside_a_trace_is_dropped_with_debug_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    qx = _Recording()

    with caplog.at_level(logging.DEBUG, logger="qorvexa"):
        qx.capture("orphan")

    assert qx.records == []
    assert "capture" in caplog.text


def test_capture_drops_invalid_attributes_with_warning(caplog: pytest.LogCaptureFixture) -> None:
    qx = _Recording()

    with caplog.at_level(logging.WARNING, logger="qorvexa"), qx.trace("run"):
        qx.capture("e", {"ok": 1, "bad": {"nested": True}})

    assert qx.of_type("event")[0]["attributes"] == {"ok": 1}
    assert "bad" in caplog.text


def test_capture_never_raises_into_user_code(caplog: pytest.LogCaptureFixture) -> None:
    class _Broken(_Recording):
        def _emit(self, record: dict[str, object]) -> None:
            raise RuntimeError("sink down")

    qx = _Broken()

    with caplog.at_level(logging.WARNING, logger="qorvexa"), qx.trace("run"):
        qx.capture("e")

    assert "sink down" not in caplog.text


def test_disabled_client_capture_is_a_no_op() -> None:
    qx = _Recording(enabled=False)

    with qx.trace("run"):
        qx.capture("e")

    assert qx.records == []


def test_current_span_returns_the_innermost_open_span() -> None:
    qx = _Recording()
    assert qx.current_span() is None

    with qx.trace("run") as root:
        assert qx.current_span() is root
        with qx.span("step") as step:
            assert qx.current_span() is step
        assert qx.current_span() is root

    assert qx.current_span() is None


def test_current_span_follows_wrap_context_into_threads() -> None:
    qx = _Recording()
    seen: list[object] = []

    def record_current() -> None:
        seen.append(qx.current_span())

    with qx.trace("run") as root:
        thread = threading.Thread(target=wrap_context(record_current))
        thread.start()
        thread.join()

    assert seen == [root]


def test_llm_span_without_set_llm_is_sent_as_custom(caplog: pytest.LogCaptureFixture) -> None:
    qx = _Recording()

    with caplog.at_level(logging.WARNING, logger="qorvexa"), qx.span("call", kind="llm") as span:
        span.set_usage(input_tokens=10)

    (record,) = qx.of_type("span")
    assert (record["kind"], record["llm"]) == ("custom", None)
    assert "set_llm" in caplog.text
