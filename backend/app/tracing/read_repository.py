"""Read queries on the telemetry tables. Every query is limited to one project."""

import uuid
from collections.abc import Collection

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.tracing.models import SpanRow, TraceRow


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
