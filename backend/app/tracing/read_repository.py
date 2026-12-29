"""Read queries on the telemetry tables. Every query is limited to one project."""

import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, UnaryExpression, and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.query import Filters, TimeRange
from app.tracing.models import SpanEventRow, SpanRow, TraceRow

SortValue = datetime | Decimal | float


@dataclass(frozen=True, slots=True)
class Order:
    column: (
        InstrumentedAttribute[datetime]
        | InstrumentedAttribute[Decimal]
        | (InstrumentedAttribute[float])
    )
    descending: bool

    def clauses(self) -> tuple[UnaryExpression[Any], UnaryExpression[str]]:
        """Ties go in the opposite direction, like the index ``start_time DESC, trace_id``."""
        if self.descending:
            return self.column.desc(), TraceRow.trace_id.asc()
        return self.column.asc(), TraceRow.trace_id.desc()

    def after(self, value: SortValue, trace_id: str) -> ColumnElement[bool]:
        """Rows that follow the row with ``value`` and ``trace_id``."""
        if self.descending:
            tie, reached = TraceRow.trace_id > trace_id, self.column <= value
        else:
            tie, reached = TraceRow.trace_id < trace_id, self.column >= value
        # ``reached`` is redundant, but it lets the index skip the previous pages.
        return and_(reached, or_(self.column != value, tie))


ORDERS: Mapping[str, Order] = {
    "-start_time": Order(TraceRow.start_time, descending=True),
    "start_time": Order(TraceRow.start_time, descending=False),
    "-cost": Order(TraceRow.cost_amount, descending=True),
    "-duration": Order(TraceRow.duration_ms, descending=True),
}


def _has_span(*conditions: ColumnElement[bool]) -> ColumnElement[bool]:
    return exists().where(
        SpanRow.project_id == TraceRow.project_id,
        SpanRow.trace_id == TraceRow.trace_id,
        *conditions,
    )


def _matches(filters: Filters) -> list[ColumnElement[bool]]:
    """Agent, workflow, environment and status are those of the trace; the rest, of any span."""
    of_trace = (
        (TraceRow.agent_name, filters.agent),
        (TraceRow.workflow_name, filters.workflow),
        (TraceRow.environment, filters.environment),
        (TraceRow.status, filters.status),
    )
    of_call = ((SpanRow.provider, filters.provider), (SpanRow.model, filters.model))
    conditions = [column == value for column, value in of_trace if value is not None]
    call = [column == value for column, value in of_call if value is not None]
    if call:
        conditions.append(_has_span(*call))
    if filters.metadata:
        conditions.append(_has_span(SpanRow.span_metadata.contains(dict(filters.metadata))))
    return conditions


async def list_traces(
    session: AsyncSession,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    order: Order,
    after: tuple[SortValue, str] | None,
    limit: int,
) -> Sequence[TraceRow]:
    statement = (
        select(TraceRow)
        .where(
            TraceRow.project_id == project_id,
            TraceRow.start_time >= period.start,
            TraceRow.start_time < period.end,
            *_matches(filters),
        )
        .order_by(*order.clauses())
        .limit(limit)
    )
    if after is not None:
        statement = statement.where(order.after(*after))
    return (await session.scalars(statement)).all()


async def get_trace(session: AsyncSession, project_id: uuid.UUID, trace_id: str) -> TraceRow | None:
    return await session.scalar(
        select(TraceRow).where(TraceRow.project_id == project_id, TraceRow.trace_id == trace_id)
    )


async def providers_by_trace(
    session: AsyncSession, project_id: uuid.UUID, trace_ids: Collection[str]
) -> dict[str, list[str]]:
    """The providers called in each trace, sorted. Traces without calls are missing."""
    statement = (
        select(SpanRow.trace_id, func.array_agg(SpanRow.provider.distinct()))
        .where(
            SpanRow.project_id == project_id,
            SpanRow.trace_id.in_(trace_ids),
            SpanRow.provider.is_not(None),
        )
        .group_by(SpanRow.trace_id)
    )
    return {
        trace_id: sorted(filter(None, names))
        for trace_id, names in await session.execute(statement)
    }


async def list_spans(
    session: AsyncSession, project_id: uuid.UUID, trace_id: str
) -> Sequence[SpanRow]:
    statement = (
        select(SpanRow)
        .where(SpanRow.project_id == project_id, SpanRow.trace_id == trace_id)
        .order_by(SpanRow.start_time, SpanRow.span_id)
    )
    return (await session.scalars(statement)).all()


async def list_events(
    session: AsyncSession, project_id: uuid.UUID, trace_id: str
) -> Sequence[SpanEventRow]:
    statement = (
        select(SpanEventRow)
        .where(SpanEventRow.project_id == project_id, SpanEventRow.trace_id == trace_id)
        .order_by(SpanEventRow.timestamp, SpanEventRow.event_id)
    )
    return (await session.scalars(statement)).all()
