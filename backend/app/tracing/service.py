"""Reading traces: filtered pages and details (API_CONTRACTS §7)."""

import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionFactory, transaction
from app.core.errors import ApiError, ErrorCode
from app.tracing import read_repository
from app.tracing.models import TraceRow
from app.tracing.schemas import TraceDetail, to_detail
from app.tracing.span_schemas import TraceSpans, to_event, to_span

_TRACE_ID = re.compile(r"[0-9a-f]{32}")


async def _find(session: AsyncSession, project_id: uuid.UUID, trace_id: str) -> TraceRow:
    row = None
    if _TRACE_ID.fullmatch(trace_id):
        row = await read_repository.get_trace(session, project_id, trace_id)
    if row is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Trace not found.")
    return row


async def get_trace(factory: SessionFactory, project_id: uuid.UUID, trace_id: str) -> TraceDetail:
    async with transaction(factory) as session:
        row = await _find(session, project_id, trace_id)
        providers = await read_repository.providers_by_trace(session, project_id, [trace_id])
    return to_detail(row, providers.get(trace_id, []))


async def get_spans(factory: SessionFactory, project_id: uuid.UUID, trace_id: str) -> TraceSpans:
    """Spans in start order. A span whose parent has not arrived is an orphan."""
    async with transaction(factory) as session:
        await _find(session, project_id, trace_id)
        rows = await read_repository.list_spans(session, project_id, trace_id)
        events = await read_repository.list_events(session, project_id, trace_id)
    known = {row.span_id for row in rows} | {None}
    return TraceSpans(
        data=[to_span(row, orphan=row.parent_span_id not in known) for row in rows],
        events=[to_event(event) for event in events],
    )
