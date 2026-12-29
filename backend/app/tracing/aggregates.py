"""Totals over many spans, for ``app.analytics``. Runs inside the caller's transaction."""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Literal, Self

from sqlalchemy import Interval, case, func, literal, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.query import Filters, TimeRange
from app.tracing.filters import span_conditions, trace_conditions
from app.tracing.models import SpanRow

GroupBy = Literal["provider", "model", "agent", "workflow"]
_GROUPS = {
    "provider": SpanRow.provider,
    "model": SpanRow.model,
    "agent": SpanRow.agent_name,
    "workflow": SpanRow.workflow_name,
}


@dataclass(frozen=True, slots=True)
class CallTotals:
    """Totals of the LLM calls of one group. A sum is ``None`` when no call reported the value.

    The latencies are ``None`` too when the query did not ask for them.
    """

    group: tuple[str | None, ...]
    requests: int
    errors: int
    cost: Decimal | None
    cost_unavailable: int
    cost_estimated: int
    input_tokens: int | None
    output_tokens: int | None
    cached_input_tokens: int | None
    reasoning_tokens: int | None
    usage_unknown: int
    latency_avg: float | None = None
    latency_p50: float | None = None
    latency_p95: float | None = None
    latency_p99: float | None = None

    @classmethod
    def empty(cls, *group: str) -> Self:
        return cls(group, 0, 0, None, 0, 0, None, None, None, None, 0)


@dataclass(frozen=True, slots=True)
class ExecutionTotals:
    """Totals of the executions of one agent or workflow (ADR 0012)."""

    name: str
    executions: int
    errors: int
    latency_avg: float | None
    latency_p50: float | None
    latency_p95: float | None
    latency_p99: float | None

    @classmethod
    def empty(cls, name: str) -> Self:
        return cls(name, 0, 0, None, None, None, None)


_ERRORS = func.count(case((SpanRow.status == "error", 1)))
_LATENCY = (
    func.avg(SpanRow.duration_ms),
    *(func.percentile_cont(q).within_group(SpanRow.duration_ms) for q in (0.5, 0.95, 0.99)),
)
_USAGE_UNKNOWN = SpanRow.input_tokens.is_(None) | SpanRow.output_tokens.is_(None)
# In the order of the fields of ``CallTotals``, after ``group`` and before the latencies.
# Percentiles sort every call, so they cost more than all the rest: only some pages ask for them.
_TOTALS = (
    func.count(),
    _ERRORS,
    func.sum(SpanRow.cost_amount),
    func.count(case((SpanRow.cost_amount.is_(None), 1))),
    func.count(case((SpanRow.cost_source == "estimated", 1))),
    func.sum(SpanRow.input_tokens),
    func.sum(SpanRow.output_tokens),
    func.sum(SpanRow.cached_input_tokens),
    func.sum(SpanRow.reasoning_tokens),
    func.count(case((_USAGE_UNKNOWN, 1))),
)


async def call_totals(
    session: AsyncSession,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    group_by: tuple[GroupBy, ...] = (),
    *,
    unnamed: bool = False,
    latency: bool = False,
) -> list[CallTotals]:
    """One row per group, the most expensive first. ``unnamed`` adds the calls without a group."""
    groups = [_GROUPS[name] for name in group_by]
    statement = (
        select(*groups, *_TOTALS, *(_LATENCY if latency else ()))
        .where(
            SpanRow.kind == "llm",
            *span_conditions(project_id, period, filters),
            *(column.is_not(None) for column in groups if not unnamed),
        )
        .group_by(*groups)
        .order_by(func.sum(SpanRow.cost_amount).desc().nulls_last(), func.count().desc(), *groups)
    )
    size = len(groups)
    rows: list[tuple[Any, ...]] = [tuple(row) for row in await session.execute(statement)]
    return [CallTotals(row[:size], *row[size:]) for row in rows]


async def call_series(
    session: AsyncSession,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    step: timedelta,
    origin: datetime,
    group_by: tuple[GroupBy, ...] = (),
    *,
    latency: bool = False,
) -> list[tuple[datetime, CallTotals]]:
    """The totals of each bucket and group that has calls, with the start of the bucket."""
    groups = [_GROUPS[name] for name in group_by]
    statement = (
        select(
            func.date_bin(literal(step, Interval), SpanRow.start_time, origin).label("bucket"),
            *groups,
            *_TOTALS,
            *(_LATENCY if latency else ()),
        )
        .where(SpanRow.kind == "llm", *span_conditions(project_id, period, filters))
        # By label: a repeated expression would have other parameters, so another meaning.
        .group_by(text("bucket"), *groups)
    )
    size = 1 + len(groups)
    rows: list[tuple[Any, ...]] = [tuple(row) for row in await session.execute(statement)]
    return [(row[0], CallTotals(row[1:size], *row[size:])) for row in rows]


async def count_traces(
    session: AsyncSession, project_id: uuid.UUID, period: TimeRange, filters: Filters
) -> int:
    statement = select(func.count()).where(*trace_conditions(project_id, period, filters))
    return await session.scalar(statement) or 0


async def error_types(
    session: AsyncSession, project_id: uuid.UUID, period: TimeRange, filters: Filters
) -> list[tuple[str, int]]:
    """The ten most frequent types among the failed LLM calls."""
    statement = (
        select(SpanRow.error_type, func.count())
        .where(
            SpanRow.kind == "llm",
            SpanRow.error_type.is_not(None),
            *span_conditions(project_id, period, filters),
        )
        .group_by(SpanRow.error_type)
        .order_by(func.count().desc(), SpanRow.error_type)
        .limit(10)
    )
    rows: list[tuple[Any, ...]] = [tuple(row) for row in await session.execute(statement)]
    return [(name, count) for name, count in rows]


async def execution_totals(
    session: AsyncSession,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    group_by: Literal["agent", "workflow"],
) -> list[ExecutionTotals]:
    """One row per name. An execution is a span whose parent does not have the same name."""
    name = _GROUPS[group_by]
    parent = aliased(SpanRow)
    parent_name = parent.agent_name if group_by == "agent" else parent.workflow_name
    # Only LLM spans have a provider and a model, and an execution is rarely one of them.
    own = replace(filters, provider=None, model=None)
    statement = (
        select(name, func.count(), _ERRORS, *_LATENCY)
        .outerjoin(
            parent,
            (parent.project_id == SpanRow.project_id) & (parent.span_id == SpanRow.parent_span_id),
        )
        .where(
            name.is_not(None),
            parent_name.is_distinct_from(name),
            *span_conditions(project_id, period, own),
        )
        .group_by(name)
    )
    rows: list[tuple[Any, ...]] = [tuple(row) for row in await session.execute(statement)]
    return [ExecutionTotals(*row) for row in rows]


async def agents_by_workflow(
    session: AsyncSession, project_id: uuid.UUID, period: TimeRange, filters: Filters
) -> dict[str, list[str]]:
    """The agents that took part in each workflow, by name."""
    statement = (
        select(SpanRow.workflow_name, SpanRow.agent_name)
        .where(
            SpanRow.workflow_name.is_not(None),
            SpanRow.agent_name.is_not(None),
            *span_conditions(project_id, period, filters),
        )
        .distinct()
        .order_by(SpanRow.workflow_name, SpanRow.agent_name)
    )
    agents: dict[str, list[str]] = {}
    rows: list[tuple[Any, ...]] = [tuple(row) for row in await session.execute(statement)]
    for workflow, agent in rows:
        agents.setdefault(workflow, []).append(agent)
    return agents
