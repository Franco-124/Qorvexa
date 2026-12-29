"""SQL for the telemetry tables. Every function runs inside the caller's transaction."""

import uuid
from collections.abc import Collection, Mapping, Sequence
from typing import Any, cast

from sqlalchemy import Table, bindparam, case, delete, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import BindParameter

from app.tracing.models import SpanEventRow, SpanRow, TraceRow

# Tables, not ORM classes: bulk statements take plain rows keyed by column name.
_TRACES = cast(Table, TraceRow.__table__)
_SPANS = cast(Table, SpanRow.__table__)
_EVENTS = cast(Table, SpanEventRow.__table__)

Row = Mapping[str, Any]
# Columns that grow with every new span, and columns copied from the root span.
SUMMED = (
    "span_count", "llm_call_count", "error_count", "usage_unknown_count", "input_tokens",
    "output_tokens", "cached_input_tokens", "reasoning_tokens", "cost_amount",
    "cost_unavailable_count", "cost_estimated_count",
)  # fmt: skip
FROM_ROOT = (
    "root_span_id", "name", "agent_name", "workflow_name", "environment", "status", "metadata",
)  # fmt: skip


async def lock_traces(session: AsyncSession, rows: Sequence[Row]) -> None:
    """Create the missing traces and lock all of them until the transaction ends.

    ``rows`` must be sorted by ``trace_id``, so that concurrent batches cannot deadlock.
    """
    statement = insert(_TRACES)
    statement = statement.on_conflict_do_update(
        index_elements=["project_id", "trace_id"],
        set_={"updated_at": statement.excluded.updated_at},
    )
    await session.execute(statement, rows)


async def insert_spans(session: AsyncSession, rows: Sequence[Row]) -> set[tuple[uuid.UUID, str]]:
    """Insert the spans that are new. Return their ``(event_id, span_id)``."""
    statement = (
        insert(_SPANS).on_conflict_do_nothing().returning(_SPANS.c.event_id, _SPANS.c.span_id)
    )
    return {(row.event_id, row.span_id) for row in await session.execute(statement, rows)}


async def insert_events(session: AsyncSession, rows: Sequence[Row]) -> set[uuid.UUID]:
    """Insert the events that are new. Return their ``event_id``."""
    statement = insert(_EVENTS).on_conflict_do_nothing().returning(_EVENTS.c.event_id)
    return {row.event_id for row in await session.execute(statement, rows)}


async def stored_span_events(
    session: AsyncSession, project_id: uuid.UUID, event_ids: Collection[uuid.UUID]
) -> set[uuid.UUID]:
    """Which of ``event_ids`` already belong to a stored span."""
    statement = select(SpanRow.event_id).where(
        SpanRow.project_id == project_id, SpanRow.event_id.in_(event_ids)
    )
    return set(await session.scalars(statement))


def _new(column: str) -> BindParameter[Any]:
    return bindparam(f"new_{column}", type_=_TRACES.c[column].type)


async def add_to_traces(session: AsyncSession, rows: Sequence[Row]) -> None:
    """Add the new spans of each trace to its row. Keys: the trace's ID and ``new_<column>``."""
    old = _TRACES.c
    first = old.span_count == 0  # until now the times came from events
    start = case((first, _new("start_time")), else_=func.least(old.start_time, _new("start_time")))
    end = case((first, _new("end_time")), else_=func.greatest(old.end_time, _new("end_time")))
    elapsed_ms = func.extract("epoch", end - start) * 1000
    no_root = old.root_span_id.is_(None)
    statement = (
        update(_TRACES)
        .where(
            old.project_id == bindparam("key_project_id"), old.trace_id == bindparam("key_trace_id")
        )
        .values(
            {column: old[column] + _new(column) for column in SUMMED}
            # The first root to arrive describes the trace; later ones only count.
            | {column: case((no_root, _new(column)), else_=old[column]) for column in FROM_ROOT}
            | {
                "start_time": start,
                "end_time": end,
                "duration_ms": case(
                    (no_root, func.coalesce(_new("duration_ms"), elapsed_ms)),
                    else_=old.duration_ms,
                ),
            }
        )
    )
    await session.execute(statement, rows)


async def delete_empty_traces(
    session: AsyncSession, project_id: uuid.UUID, trace_ids: Collection[str]
) -> None:
    has_events = exists().where(
        SpanEventRow.project_id == TraceRow.project_id, SpanEventRow.trace_id == TraceRow.trace_id
    )
    await session.execute(
        delete(TraceRow)
        .where(
            TraceRow.project_id == project_id,
            TraceRow.trace_id.in_(trace_ids),
            TraceRow.span_count == 0,
            ~has_events,
        )
        .execution_options(synchronize_session=False)
    )
