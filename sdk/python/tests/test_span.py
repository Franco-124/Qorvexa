"""The ``Span`` handle and the immutable ``SpanData`` it emits when it ends (SDK_API §3.3-3.4)."""

import logging
import time
from decimal import Decimal

import pytest

from qorvexa.context import SpanContext
from qorvexa.ids import new_span_id, new_trace_id, parse_traceparent
from qorvexa.span import LlmInfo, ReportedCost, Span, SpanData, SpanError, Usage


def _open(kind: str = "custom", *, capture_content: bool = False) -> tuple[Span, list[SpanData]]:
    ended: list[SpanData] = []
    ctx = SpanContext(new_trace_id(), new_span_id(), agent="support", workflow="refunds")
    span = Span(
        ctx,
        name="step",
        kind=kind,
        parent_span_id="a3ce929d0e0e4736",
        metadata={"k": 5},
        capture_content=capture_content,
        on_end=ended.append,
    )
    return span, ended


def test_end_emits_one_immutable_record_with_identity_and_timing() -> None:
    before = time.time_ns()
    span, ended = _open("tool")

    span.end()
    span.end()

    assert len(ended) == 1
    data = ended[0]
    assert (data.trace_id, data.span_id) == (span.trace_id, span.span_id)
    assert data.parent_span_id == "a3ce929d0e0e4736"
    assert (data.kind, data.name, data.status, data.error) == ("tool", "step", "success", None)
    assert (data.agent, data.workflow) == ("support", "refunds")
    assert data.start_time_ns >= before
    assert data.duration_ns >= 0
    assert data.event_id
    assert dict(data.metadata) == {"k": 5}
    with pytest.raises(TypeError):
        data.metadata["k"] = 6  # type: ignore[index]


def test_exception_marks_error_with_type_and_truncated_message() -> None:
    span, ended = _open()

    span.end(ValueError("x" * 5000))

    assert ended[0].status == "error"
    assert ended[0].error == SpanError(type="ValueError", message="x" * 2048)


def test_set_error_marks_error_without_exception() -> None:
    span, ended = _open()

    span.set_error("RateLimited", "slow down")
    span.end()

    assert ended[0].error == SpanError(type="RateLimited", message="slow down")


def test_set_metadata_keeps_valid_values_and_warns_on_invalid(
    caplog: pytest.LogCaptureFixture,
) -> None:
    span, ended = _open()

    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        span.set_metadata(returned=3, ok=True, note=None, bad=[1, 2])
    span.end()

    assert dict(ended[0].metadata) == {"k": 5, "returned": 3, "ok": True, "note": None}
    assert "bad" in caplog.text
    assert "[1, 2]" not in caplog.text


def test_llm_span_collects_provider_usage_and_reported_cost() -> None:
    span, ended = _open("llm")

    span.set_usage(input_tokens=1000, output_tokens=500, cached_input_tokens=200)
    span.set_llm("openai", "gpt-4.1-mini")
    span.set_reported_cost("0.0012")
    span.end()

    assert ended[0].llm == LlmInfo(
        provider="openai",
        model="gpt-4.1-mini",
        usage=Usage(input_tokens=1000, output_tokens=500, cached_input_tokens=200),
        reported_cost=ReportedCost(amount=Decimal("0.0012"), currency="USD"),
    )


def test_llm_methods_on_other_kinds_warn_and_are_ignored(
    caplog: pytest.LogCaptureFixture,
) -> None:
    span, ended = _open("tool")

    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        span.set_llm("openai", "gpt-4.1-mini")
        span.set_usage(input_tokens=10)
    span.end()

    assert ended[0].llm is None
    assert "set_usage" in caplog.text


def test_negative_usage_is_rejected() -> None:
    span, ended = _open("llm")

    span.set_llm("openai", "gpt-4.1-mini")
    span.set_usage(input_tokens=-1)
    span.end()

    assert ended[0].llm is not None
    assert ended[0].llm.usage is None


def test_content_requires_capture_content() -> None:
    off, off_ended = _open()
    on, on_ended = _open(capture_content=True)

    for span in (off, on):
        span.set_content(input=[{"role": "user", "content": "hi"}], output="hello")
        span.end()

    assert off_ended[0].content is None
    assert on_ended[0].content is not None
    assert on_ended[0].content.output == "hello"


def test_changes_after_end_are_ignored() -> None:
    span, ended = _open()
    span.end()

    span.set_metadata(late=1)
    span.set_error("Late")

    assert "late" not in ended[0].metadata
    assert ended[0].status == "success"


def test_traceparent_round_trips() -> None:
    span, _ = _open()

    parsed = parse_traceparent(span.traceparent())

    assert parsed is not None
    assert (parsed.trace_id, parsed.span_id) == (span.trace_id, span.span_id)


def test_failing_on_end_is_logged_not_raised(caplog: pytest.LogCaptureFixture) -> None:
    def broken(_: SpanData) -> None:
        raise RuntimeError("sink down")

    span = Span(SpanContext(new_trace_id(), new_span_id()), name="s", kind="custom", on_end=broken)

    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        span.end()

    assert "sink down" not in caplog.text
    assert "span" in caplog.text.lower()
