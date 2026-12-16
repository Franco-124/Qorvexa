"""Client.trace() and Client.span(): nesting, inheritance, errors, decorators (SDK_API §3)."""

import asyncio
import logging

import pytest

from qorvexa import Client
from qorvexa.context import current_context
from qorvexa.span import SpanData


class _Recording(Client):
    def __init__(self, *, enabled: bool = True, capture_content: bool = False) -> None:
        super().__init__(api_key="qvx_test", enabled=enabled, capture_content=capture_content)
        self.spans: list[SpanData] = []

    def _on_span_end(self, data: SpanData) -> None:
        self.spans.append(data)

    def by_name(self, name: str) -> SpanData:
        return next(span for span in self.spans if span.name == name)


def test_trace_is_root_and_span_is_its_child_with_inherited_attribution() -> None:
    qx = _Recording()

    with qx.trace("agent-run", agent="support", workflow="refunds", metadata={"tier": "gold"}):
        with qx.span("retrieve", kind="retrieval"):
            pass
        with qx.span("bill", kind="tool", agent="billing"):
            pass

    root, retrieve, bill = (qx.by_name(n) for n in ("agent-run", "retrieve", "bill"))
    assert (root.kind, root.parent_span_id, dict(root.metadata)) == (
        "trace",
        None,
        {"tier": "gold"},
    )
    assert {retrieve.trace_id, bill.trace_id} == {root.trace_id}
    assert retrieve.parent_span_id == bill.parent_span_id == root.span_id
    assert (retrieve.agent, retrieve.workflow) == ("support", "refunds")
    assert (bill.agent, bill.workflow) == ("billing", "refunds")
    assert current_context() is None


def test_trace_inside_trace_starts_a_new_trace() -> None:
    qx = _Recording()

    with qx.trace("outer"), qx.trace("inner"):
        pass

    outer, inner = qx.by_name("outer"), qx.by_name("inner")
    assert inner.trace_id != outer.trace_id
    assert inner.parent_span_id is None


def test_span_without_trace_becomes_root_of_a_new_trace() -> None:
    qx = _Recording()

    with qx.span("orphan", kind="tool") as span:
        pass

    assert (qx.spans[0].kind, qx.spans[0].parent_span_id) == ("tool", None)
    assert qx.spans[0].trace_id == span.trace_id


def test_exception_marks_error_and_reraises_the_same_object() -> None:
    qx = _Recording()
    boom = KeyError("missing")

    with pytest.raises(KeyError) as raised, qx.trace("run"), qx.span("step"):
        raise boom

    assert raised.value is boom
    assert [(s.name, s.status) for s in qx.spans] == [("step", "error"), ("run", "error")]
    step_error = qx.by_name("step").error
    assert step_error is not None
    assert step_error.type == "KeyError"
    assert current_context() is None


def test_sync_decorator_creates_a_span_per_call_and_keeps_function_identity() -> None:
    qx = _Recording()

    @qx.span("double", kind="tool")
    def double(value: int) -> int:
        """Double it."""
        return value * 2

    with qx.trace("run"):
        results = [double(1), double(2)]

    assert results == [2, 4]
    assert double.__name__ == "double"
    assert double.__doc__ == "Double it."
    calls = [s for s in qx.spans if s.name == "double"]
    assert len({s.span_id for s in calls}) == 2
    assert {s.parent_span_id for s in calls} == {qx.by_name("run").span_id}


def test_async_decorator_and_gather_parent_to_the_trace() -> None:
    qx = _Recording()

    @qx.span("fetch", kind="retrieval")
    async def fetch(index: int) -> int:
        await asyncio.sleep(0)
        return index

    async def main() -> list[int]:
        async with qx.trace("run"):
            return await asyncio.gather(*(fetch(i) for i in range(3)))

    assert asyncio.run(main()) == [0, 1, 2]
    fetches = [s for s in qx.spans if s.name == "fetch"]
    assert len(fetches) == 3
    assert {s.parent_span_id for s in fetches} == {qx.by_name("run").span_id}


def test_async_decorator_records_error_and_reraises() -> None:
    qx = _Recording()

    @qx.span("fail")
    async def fail() -> None:
        raise ValueError("bad")

    with pytest.raises(ValueError, match="bad"):
        asyncio.run(fail())

    assert qx.spans[0].status == "error"


def test_traceparent_continues_a_remote_trace() -> None:
    qx = _Recording()
    with qx.trace("caller") as caller:
        header = caller.traceparent()

    with qx.trace("callee", traceparent=header):
        pass

    callee = qx.by_name("callee")
    assert (callee.trace_id, callee.parent_span_id) == (caller.trace_id, caller.span_id)


def test_invalid_traceparent_starts_a_new_trace() -> None:
    qx = _Recording()

    with qx.trace("callee", traceparent="garbage"):
        pass

    assert qx.spans[0].parent_span_id is None


def test_unknown_kind_falls_back_to_custom_with_warning(caplog: pytest.LogCaptureFixture) -> None:
    qx = _Recording()

    with caplog.at_level(logging.WARNING, logger="qorvexa"), qx.span("s", kind="trace"):
        pass

    assert qx.spans[0].kind == "custom"
    assert "kind" in caplog.text


def test_disabled_client_runs_code_without_recording_or_context() -> None:
    qx = _Recording(enabled=False)

    with qx.trace("run") as span:
        assert current_context() is None
        span.set_metadata(k=1)

    assert qx.spans == []


def test_capture_content_flag_reaches_spans() -> None:
    qx = _Recording(capture_content=True)

    with qx.span("s") as span:
        span.set_content(input="question")

    assert qx.spans[0].content is not None
