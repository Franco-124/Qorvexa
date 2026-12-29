"""Idempotent storage of spans and events, and the totals of their trace (ADR 0003, ADR 0005)."""

import asyncio
import random
import secrets
import uuid
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.database import SessionFactory, create_session_factory, transaction
from app.tracing.records import NewEvent, NewSpan
from app.tracing.store import Outcome, store_records

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
ACCEPTED, DUPLICATE, CONFLICT = Outcome.ACCEPTED, Outcome.DUPLICATE, Outcome.CONFLICT


class Store:
    """A fresh project and the few operations the tests need."""

    def __init__(self, factory: SessionFactory) -> None:
        self.factory = factory
        self.project_id = uuid.uuid4()

    async def add_project(self) -> None:
        async with transaction(self.factory) as session:
            await session.execute(
                text(
                    "INSERT INTO projects (id, workspace_id, name, slug) "
                    "VALUES (:id, '00000000-0000-7000-8000-000000000001', 'p', :slug)"
                ),
                {"id": self.project_id, "slug": self.project_id.hex},
            )

    async def save(self, *records: NewSpan | NewEvent) -> Sequence[Outcome]:
        async with transaction(self.factory) as session:
            return await store_records(session, self.project_id, records, NOW)

    async def rows(self, table: str) -> list[dict[str, Any]]:
        async with transaction(self.factory) as session:
            statement = text(f"SELECT * FROM {table} WHERE project_id = :id")  # noqa: S608
            result = await session.execute(statement, {"id": self.project_id})
            return [dict(row) for row in result.mappings()]

    async def trace(self) -> dict[str, Any]:
        (row,) = await self.rows("traces")
        return row


@pytest.fixture
async def store(migrated_database_url: str) -> AsyncIterator[Store]:
    engine = create_async_engine(migrated_database_url, pool_size=10)
    try:
        store = Store(create_session_factory(engine))
        await store.add_project()
        yield store
    finally:
        await engine.dispose()


TRACE = "a" * 32


def _span(start: float = 0, seconds: float = 1, **values: object) -> NewSpan:
    begin = NOW + timedelta(seconds=start)
    defaults: dict[str, Any] = {
        "event_id": uuid.uuid4(),
        "trace_id": TRACE,
        "span_id": secrets.token_hex(8),
        "parent_span_id": "f" * 16,
        "kind": "tool",
        "name": "step",
        "status": "success",
        "start_time": begin,
        "end_time": begin + timedelta(seconds=seconds),
        "duration_ms": seconds * 1000,
        "sdk_name": "test",
        "sdk_version": "1",
    }
    return NewSpan(**{**defaults, **values})


def _llm(cost: str | None = "0.0000000001", **values: object) -> NewSpan:
    defaults: dict[str, Any] = {
        "kind": "llm",
        "provider": "openai",
        "model": "m",
        "input_tokens": 10,
        "output_tokens": 5,
        "cost_source": "unavailable" if cost is None else "calculated",
        "cost_amount": None if cost is None else Decimal(cost),
        "cost_currency": None if cost is None else "USD",
    }
    return _span(**{**defaults, **values})


def _event(**values: object) -> NewEvent:
    defaults: dict[str, Any] = {
        "event_id": uuid.uuid4(),
        "trace_id": TRACE,
        "span_id": None,
        "name": "cache.miss",
        "timestamp": NOW,
        "attributes": {"a": 1},
    }
    return NewEvent(**{**defaults, **values})


async def test_totals_sum_the_spans_and_details_come_from_the_root(store: Store) -> None:
    root = _span(
        0, 4, parent_span_id=None, kind="trace", name="support", agent_name="agent",
        workflow_name="flow", environment="prod", metadata={"tier": "pro"}
    )  # fmt: skip

    outcomes = await store.save(
        _llm("0.5", cached_input_tokens=4, reasoning_tokens=2),
        _llm("0.25", cost_source="estimated", cost_reason="missing_price_dimension"),
        _llm(None, output_tokens=None, cost_reason="missing_usage"),
        _span(status="error", error_type="E"),
        root,
    )

    trace = await store.trace()
    assert outcomes == [ACCEPTED] * 5
    assert (trace["root_span_id"], trace["name"], trace["status"]) == (
        root.span_id, "support", "success"
    )  # fmt: skip
    assert (trace["agent_name"], trace["workflow_name"], trace["environment"]) == (
        "agent", "flow", "prod"
    )  # fmt: skip
    assert trace["metadata"] == {"tier": "pro"}
    assert trace["duration_ms"] == 4000
    assert (trace["span_count"], trace["llm_call_count"], trace["error_count"]) == (5, 3, 1)
    assert (trace["input_tokens"], trace["output_tokens"]) == (30, 10)
    assert (trace["cached_input_tokens"], trace["reasoning_tokens"]) == (4, 2)
    assert trace["cost_amount"] == Decimal("0.75")
    assert (trace["cost_unavailable_count"], trace["cost_estimated_count"]) == (1, 1)
    assert trace["usage_unknown_count"] == 1


async def test_unknown_values_are_stored_as_null(store: Store) -> None:
    await store.save(_llm(None, input_tokens=None))

    (row,) = await store.rows("spans")

    unknown = ("input_tokens", "cost_amount", "usage_details", "content", "error_type")
    assert [row[column] for column in unknown] == [None] * len(unknown)


async def test_duplicates_are_ignored_and_do_not_count_twice(store: Store) -> None:
    span, event = _llm("0.1"), _event()

    first = await store.save(span, event, span, event)
    before = await store.trace()
    again = await store.save(event, span)

    after = await store.trace()
    assert first == [ACCEPTED, ACCEPTED, DUPLICATE, DUPLICATE]
    assert again == [DUPLICATE, DUPLICATE]
    assert after["span_count"] == before["span_count"] == 1
    assert after["cost_amount"] == Decimal("0.1")
    assert len(await store.rows("span_events")) == 1


async def test_a_reused_span_id_is_a_conflict_and_leaves_no_empty_trace(store: Store) -> None:
    span = _span()
    twin = _span(span_id=span.span_id, trace_id="b" * 32)

    assert await store.save(span, twin) == [ACCEPTED, CONFLICT]
    assert await store.save(twin) == [CONFLICT]

    assert (await store.trace())["span_count"] == 1


async def test_the_order_of_arrival_does_not_matter(store: Store) -> None:
    child = _llm(start=1, seconds=5)
    root = _span(0, 3, parent_span_id=None, status="error", error_type="E")

    await store.save(_event(timestamp=NOW + timedelta(seconds=9)))
    only_event = await store.trace()
    await store.save(child)
    incomplete = await store.trace()
    await store.save(root)
    complete = await store.trace()

    assert (only_event["status"], only_event["span_count"]) == ("incomplete", 0)
    assert (incomplete["status"], incomplete["duration_ms"]) == ("incomplete", 5000)
    assert incomplete["start_time"] == child.start_time
    assert incomplete["end_time"] == child.end_time
    assert (complete["status"], complete["duration_ms"]) == ("error", 3000)
    assert (complete["start_time"], complete["end_time"]) == (root.start_time, child.end_time)

    late_root = _span(-5, 1, parent_span_id=None, name="late")
    await store.save(late_root)
    last = await store.trace()
    assert (last["root_span_id"], last["duration_ms"]) == (root.span_id, 3000)
    assert (last["start_time"], last["span_count"]) == (late_root.start_time, 3)


async def test_concurrent_overlapping_batches_count_every_span_once(store: Store) -> None:
    traces = [f"{number:032x}" for number in range(1, 5)]
    spans = [_llm("0.01", trace_id=traces[index % 4]) for index in range(80)]
    batches = [random.sample(spans, 40) for _ in range(12)] + [spans[:40], spans[40:]]

    results = await asyncio.gather(*(store.save(*batch) for batch in batches))

    outcomes = [outcome for result in results for outcome in result]
    assert outcomes.count(ACCEPTED) == 80
    assert outcomes.count(CONFLICT) == 0
    for trace in await store.rows("traces"):
        assert trace["span_count"] == 20
        assert trace["cost_amount"] == Decimal("0.20")


async def test_projects_do_not_share_ids(store: Store) -> None:
    other = Store(store.factory)
    await other.add_project()
    span = _span()

    assert await store.save(span) == [ACCEPTED]
    assert await other.save(span) == [ACCEPTED]
    assert (await store.trace())["span_count"] == 1
