"""Spans and events as the API shows them (API_CONTRACTS §7)."""

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.core.timestamps import UtcTimestamp
from app.tracing.models import SpanEventRow, SpanRow
from app.tracing.schemas import Money


class _FromRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SpanErrorOut(BaseModel):
    type: str
    message: str | None


class SpanUsage(_FromRow):
    """``None`` means that the provider did not report the value."""

    input_tokens: int | None
    output_tokens: int | None
    cached_input_tokens: int | None
    cache_write_input_tokens: int | None
    reasoning_tokens: int | None


class SpanCost(BaseModel):
    amount: Money | None
    currency: str | None
    source: str
    reason: str | None
    pricing_record_id: uuid.UUID | None


class SpanOut(BaseModel):
    """``usage`` and ``cost`` are ``None`` on spans that are not LLM calls."""

    span_id: str
    parent_span_id: str | None
    orphan: bool
    kind: str
    name: str
    status: str
    error: SpanErrorOut | None
    start_time: UtcTimestamp
    duration_ms: float
    agent_name: str | None
    workflow_name: str | None
    provider: str | None
    model: str | None
    usage: SpanUsage | None
    cost: SpanCost | None
    metadata: dict[str, Any]
    content: dict[str, Any] | None


class EventOut(_FromRow):
    event_id: uuid.UUID
    span_id: str | None
    name: str
    timestamp: UtcTimestamp
    attributes: dict[str, Any]


class TraceSpans(BaseModel):
    data: list[SpanOut]
    events: list[EventOut]


def to_span(row: SpanRow, *, orphan: bool) -> SpanOut:
    return SpanOut(
        span_id=row.span_id,
        parent_span_id=row.parent_span_id,
        orphan=orphan,
        kind=row.kind,
        name=row.name,
        status=row.status,
        error=SpanErrorOut(type=row.error_type, message=row.error_message)
        if row.error_type
        else None,
        start_time=row.start_time,
        duration_ms=row.duration_ms,
        agent_name=row.agent_name,
        workflow_name=row.workflow_name,
        provider=row.provider,
        model=row.model,
        usage=SpanUsage.model_validate(row) if row.kind == "llm" else None,
        cost=_cost(row),
        metadata=row.span_metadata,
        content=row.content,
    )


def _cost(row: SpanRow) -> SpanCost | None:
    if row.cost_source is None:
        return None
    return SpanCost(
        amount=row.cost_amount,
        currency=row.cost_currency,
        source=row.cost_source,
        reason=row.cost_reason,
        pricing_record_id=row.pricing_record_id,
    )


def to_event(row: SpanEventRow) -> EventOut:
    return EventOut.model_validate(row)
