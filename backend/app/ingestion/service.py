"""Prices valid records, applies the content policy and stores them in one transaction."""

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionFactory, transaction
from app.ingestion.records import Content, EventRecord, Llm, SdkInfo, SpanRecord
from app.ingestion.validation import IndexedRecord, Rejection, ValidatedBatch
from app.pricing.engine import calculate_cost, select_price
from app.pricing.service import load_prices
from app.pricing.types import PriceRecord, ReportedCost, Usage
from app.projects.service import allows_content
from app.tracing.records import NewEvent, NewSpan
from app.tracing.store import Outcome, store_records


@dataclass(frozen=True, slots=True)
class IngestResult:
    accepted: int
    duplicates: int
    rejected: list[Rejection]


async def ingest(
    factory: SessionFactory,
    project_id: uuid.UUID,
    batch: ValidatedBatch,
    now: datetime,
    max_content_chars: int,
) -> IngestResult:
    """Store the valid records of ``batch``. Resending it is harmless."""
    records = [item.record for item in batch.records]
    outcomes: list[Outcome] = []
    if records:
        async with transaction(factory) as session:
            prices = await load_prices(session, _models_to_price(records))
            keep_content = await _keeps_content(session, project_id, records)
            new = [
                _new_span(record, batch.sdk, prices, max_content_chars if keep_content else None)
                if isinstance(record, SpanRecord)
                else _new_event(record)
                for record in records
            ]
            outcomes = await store_records(session, project_id, new, now)
    conflicts = [
        _conflict(item)
        for item, outcome in zip(batch.records, outcomes, strict=True)
        if outcome is Outcome.CONFLICT
    ]
    return IngestResult(
        accepted=outcomes.count(Outcome.ACCEPTED),
        duplicates=outcomes.count(Outcome.DUPLICATE),
        rejected=sorted([*batch.rejected, *conflicts], key=lambda rejection: rejection.index),
    )


def _conflict(item: IndexedRecord) -> Rejection:
    message = "span_id: already used by a span with another event_id"
    return Rejection(item.index, str(item.record.event_id), "conflict", message)


def _models_to_price(records: Sequence[SpanRecord | EventRecord]) -> set[tuple[str, str]]:
    return {
        (record.llm.provider, record.llm.model)
        for record in records
        if isinstance(record, SpanRecord) and record.llm and not record.llm.reported_cost
    }


async def _keeps_content(
    session: AsyncSession, project_id: uuid.UUID, records: Sequence[SpanRecord | EventRecord]
) -> bool:
    has_content = any(isinstance(record, SpanRecord) and record.content for record in records)
    return has_content and await allows_content(session, project_id)


def _new_event(event: EventRecord) -> NewEvent:
    return NewEvent(**event.model_dump(exclude={"event_type"}))


def _new_span(
    span: SpanRecord, sdk: SdkInfo, prices: Sequence[PriceRecord], max_content_chars: int | None
) -> NewSpan:
    """``max_content_chars`` is ``None`` when the content must be dropped."""
    return NewSpan(
        **span.model_dump(exclude={"event_type", "error", "llm", "content"}),
        **(_llm_columns(span.llm, span.start_time, prices) if span.llm else {}),
        error_type=span.error.type if span.error else None,
        error_message=span.error.message if span.error else None,
        content=(
            _limited(span.content, max_content_chars)
            if span.content and max_content_chars
            else None
        ),
        sdk_name=sdk.name,
        sdk_version=sdk.version,
    )


def _llm_columns(llm: Llm, at: datetime, prices: Sequence[PriceRecord]) -> dict[str, Any]:
    tokens = llm.usage.model_dump(exclude={"details"}) if llm.usage else {}
    reported = llm.reported_cost
    cost = calculate_cost(
        Usage(**tokens) if llm.usage else None,
        select_price(prices, llm.provider, llm.model, at),
        ReportedCost(reported.amount, reported.currency) if reported else None,
    )
    return {
        "provider": llm.provider,
        "model": llm.model,
        **tokens,
        "usage_details": llm.usage.details if llm.usage else None,
        "cost_amount": cost.amount,
        "cost_currency": cost.currency,
        "cost_source": cost.source,
        "cost_reason": cost.reason,
        "cost_method": cost.method,
        "pricing_record_id": cost.pricing_record_id,
    }


def _limited(content: Content, max_chars: int) -> dict[str, Any]:
    """The content, with a side that is too long replaced by the start of its JSON text."""
    result: dict[str, Any] = {}
    for side, value in (("input", content.input), ("output", content.output)):
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if len(text) > max_chars:
            result |= {side: text[:max_chars], "truncated": True}
        else:
            result[side] = value
    return result
