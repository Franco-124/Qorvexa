"""Context propagation: nesting, async tasks, ``gather`` and threads (SDK_API §6)."""

import asyncio
import logging
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

import qorvexa
from qorvexa.context import SpanContext, attach, current_context, detach, wrap_context
from qorvexa.ids import new_span_id, new_trace_id


def _root(**overrides: str | None) -> SpanContext:
    values: dict[str, str | None] = {"agent": None, "workflow": None, **overrides}
    return SpanContext(new_trace_id(), new_span_id(), **values)


@contextmanager
def _active(ctx: SpanContext) -> Iterator[SpanContext]:
    token = attach(ctx)
    try:
        yield ctx
    finally:
        detach(token)


def test_no_context_by_default() -> None:
    assert current_context() is None


def test_child_inherits_trace_agent_and_workflow() -> None:
    root = _root(agent="support", workflow="refunds")

    child = root.child(new_span_id())

    assert child.trace_id == root.trace_id
    assert (child.agent, child.workflow) == ("support", "refunds")
    assert child.span_id != root.span_id


def test_child_overrides_agent_and_workflow() -> None:
    child = _root(agent="support", workflow="refunds").child(new_span_id(), agent="billing")

    assert (child.agent, child.workflow) == ("billing", "refunds")


def test_nested_sync_attach_restores_parent_on_exit() -> None:
    root = _root()
    with _active(root):
        child = root.child(new_span_id())
        with _active(child):
            assert current_context() is child
        assert current_context() is root
    assert current_context() is None


def test_nesting_survives_await() -> None:
    async def inner() -> SpanContext | None:
        await asyncio.sleep(0)
        return current_context()

    async def outer(root: SpanContext) -> SpanContext | None:
        with _active(root):
            return await inner()

    root = _root()

    assert asyncio.run(outer(root)) is root


def test_gather_branches_see_parent_and_stay_isolated() -> None:
    async def branch(parent: SpanContext) -> tuple[SpanContext | None, SpanContext | None]:
        seen_parent = current_context()
        with _active(parent.child(new_span_id())) as mine:
            await asyncio.sleep(0)
            assert current_context() is mine
        return seen_parent, current_context()

    async def main(root: SpanContext) -> list[tuple[SpanContext | None, SpanContext | None]]:
        with _active(root):
            return await asyncio.gather(*(branch(root) for _ in range(5)))

    root = _root()

    assert asyncio.run(main(root)) == [(root, root)] * 5


def test_create_task_inherits_context() -> None:
    async def read_context() -> SpanContext | None:
        return current_context()

    async def main(root: SpanContext) -> SpanContext | None:
        with _active(root):
            return await asyncio.create_task(read_context())

    root = _root()

    assert asyncio.run(main(root)) is root


def test_plain_thread_does_not_inherit_context() -> None:
    seen: list[SpanContext | None] = []
    with _active(_root()):
        thread = threading.Thread(target=lambda: seen.append(current_context()))
        thread.start()
        thread.join()

    assert seen == [None]


def test_wrap_context_carries_parent_into_thread() -> None:
    root = _root()
    seen: list[SpanContext | None] = []

    def record() -> None:
        seen.append(current_context())

    with _active(root):
        thread = threading.Thread(target=wrap_context(record))
    thread.start()
    thread.join()

    assert seen == [root]


def test_wrapped_callable_runs_concurrently_in_executor_map() -> None:
    root = _root()
    barrier = threading.Barrier(4)

    def work(index: int) -> tuple[int, SpanContext | None]:
        barrier.wait(timeout=5)
        with _active(root.child(new_span_id())):
            pass
        return index, current_context()

    with _active(root):
        wrapped = wrap_context(work)
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(wrapped, range(4)))

    assert results == [(i, root) for i in range(4)]


def test_wrap_context_preserves_metadata_return_value_and_exceptions() -> None:
    def compute(value: int) -> int:
        """Doc."""
        if value < 0:
            raise ValueError("negative")
        return value * 2

    wrapped = wrap_context(compute)

    assert wrapped(21) == 42
    assert (wrapped.__name__, wrapped.__doc__) == ("compute", "Doc.")
    with pytest.raises(ValueError, match="negative"):
        wrapped(-1)


def test_wrap_context_is_exported_at_package_level() -> None:
    assert qorvexa.wrap_context is wrap_context


def test_detach_with_foreign_token_logs_and_does_not_raise(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def make_token() -> object:
        return attach(_root())

    foreign = asyncio.run(make_token())

    with caplog.at_level(logging.DEBUG, logger="qorvexa"):
        detach(foreign)  # type: ignore[arg-type]

    assert any(r.name == "qorvexa" for r in caplog.records)
    assert current_context() is None
