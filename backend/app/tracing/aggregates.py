"""Totals over many spans, for ``app.analytics``. Runs inside the caller's transaction."""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.query import Filters, TimeRange
from app.tracing.filters import span_conditions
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
    """Totals of the LLM calls of one group. A sum is ``None`` when no call reported the value."""

    group: tuple[str, ...]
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
    latency_avg: float | None
    latency_p50: float | None
    latency_p95: float | None
    latency_p99: float | None


_USAGE_UNKNOWN = SpanRow.input_tokens.is_(None) | SpanRow.output_tokens.is_(None)
# In the order of the fields of ``CallTotals``, after ``group``.
_TOTALS = (
    func.count(),
    func.count(case((SpanRow.status == "error", 1))),
    func.sum(SpanRow.cost_amount),
    func.count(case((SpanRow.cost_amount.is_(None), 1))),
    func.count(case((SpanRow.cost_source == "estimated", 1))),
    func.sum(SpanRow.input_tokens),
    func.sum(SpanRow.output_tokens),
    func.sum(SpanRow.cached_input_tokens),
    func.sum(SpanRow.reasoning_tokens),
    func.count(case((_USAGE_UNKNOWN, 1))),
    func.avg(SpanRow.duration_ms),
    *(func.percentile_cont(q).within_group(SpanRow.duration_ms) for q in (0.5, 0.95, 0.99)),
)


async def call_totals(
    session: AsyncSession,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    group_by: tuple[GroupBy, ...] = (),
) -> list[CallTotals]:
    """One row per group, the most expensive first. Calls without a group are left out."""
    groups = [_GROUPS[name] for name in group_by]
    statement = (
        select(*groups, *_TOTALS)
        .where(
            SpanRow.kind == "llm",
            *span_conditions(project_id, period, filters),
            *(column.is_not(None) for column in groups),
        )
        .group_by(*groups)
        .order_by(func.sum(SpanRow.cost_amount).desc().nulls_last(), func.count().desc(), *groups)
    )
    size = len(groups)
    rows: list[tuple[Any, ...]] = [tuple(row) for row in await session.execute(statement)]
    return [CallTotals(row[:size], *row[size:]) for row in rows]
