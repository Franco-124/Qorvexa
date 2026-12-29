"""Deletion of whole traces, for the retention job."""

import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.tracing.models import SpanEventRow, SpanRow, TraceRow


async def delete_traces(
    session: AsyncSession, project_id: uuid.UUID, before: datetime | None, limit: int
) -> int:
    """Delete up to ``limit`` traces with their spans and events, and return how many.

    Only traces that started before ``before``, or any when it is ``None``. Traces that ingestion
    is updating right now are left for the next run.
    """
    due = select(TraceRow.trace_id).where(TraceRow.project_id == project_id)
    if before is not None:
        due = due.where(TraceRow.start_time < before)
    locked = due.order_by(TraceRow.start_time).limit(limit).with_for_update(skip_locked=True)
    ids = (await session.scalars(locked)).all()
    if ids:
        for table in (SpanEventRow, SpanRow, TraceRow):
            await session.execute(
                delete(table)
                .where(table.project_id == project_id, table.trace_id.in_(ids))
                .execution_options(synchronize_session=False)
            )
    return len(ids)
