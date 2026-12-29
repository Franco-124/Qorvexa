"""Reading traces: filtered pages and details (API_CONTRACTS §7)."""

import math
import re
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionFactory, transaction
from app.core.errors import ApiError, ErrorCode
from app.core.pagination import Cursor, decode_cursor, encode_cursor, invalid_cursor
from app.core.query import Filters, TimeRange
from app.tracing import read_repository
from app.tracing.models import TraceRow
from app.tracing.read_repository import ORDERS, SortValue
from app.tracing.schemas import TraceDetail, TracePage, to_detail, to_summary
from app.tracing.span_schemas import TraceSpans, to_event, to_span

TraceSort = Literal["start_time", "-start_time", "-cost", "-duration"]
_TRACE_ID = re.compile(r"[0-9a-f]{32}")


def _sort_text(row: TraceRow, sort: TraceSort) -> str:
    match sort:
        case "-cost":
            return str(row.cost_amount)
        case "-duration":
            return repr(row.duration_ms)
        case _:
            return row.start_time.isoformat()


def _sort_value(text: str, sort: TraceSort) -> SortValue:
    """The inverse of ``_sort_text``. Raises ``ValueError`` for anything it cannot return."""
    match sort:
        case "-cost":
            value: SortValue = Decimal(text)
        case "-duration":
            value = float(text)
        case _:
            value = datetime.fromisoformat(text)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("naive timestamp")
    elif not math.isfinite(value) or not 0 <= value < 10**10:
        raise ValueError("out of range")
    return value


def _position(cursor: str, sort: TraceSort) -> tuple[SortValue, str]:
    decoded = decode_cursor(cursor, sort)
    if not _TRACE_ID.fullmatch(decoded.id):
        raise invalid_cursor()
    try:
        return _sort_value(decoded.value, sort), decoded.id
    except (ValueError, InvalidOperation):
        raise invalid_cursor() from None


async def list_traces(
    factory: SessionFactory,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    sort: TraceSort,
    cursor: str | None,
    limit: int,
) -> TracePage:
    after = None if cursor is None else _position(cursor, sort)
    async with transaction(factory) as session:
        rows = await read_repository.list_traces(
            session, project_id, period, filters, ORDERS[sort], after, limit + 1
        )
        page = rows[:limit]
        ids = [row.trace_id for row in page]
        providers = await read_repository.providers_by_trace(session, project_id, ids)
    has_more = len(rows) > limit
    last = Cursor(sort, _sort_text(page[-1], sort), page[-1].trace_id) if has_more else None
    return TracePage(
        data=[to_summary(row, providers.get(row.trace_id, [])) for row in page],
        next_cursor=encode_cursor(last) if last else None,
        has_more=has_more,
    )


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
