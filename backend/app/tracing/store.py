"""Idempotent storage of spans and events with incremental trace totals (DATA_MODEL §6.1)."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import fields
from datetime import datetime
from decimal import Decimal
from enum import Enum, auto
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.tracing import repository
from app.tracing.records import NewEvent, NewSpan

INCOMPLETE = "incomplete"  # the root span has not arrived


class Outcome(Enum):
    ACCEPTED = auto()
    DUPLICATE = auto()
    CONFLICT = auto()  # the span ID is already used by another event ID


async def store_records(
    session: AsyncSession,
    project_id: uuid.UUID,
    records: Sequence[NewSpan | NewEvent],
    now: datetime,
) -> list[Outcome]:
    """Store what is new and return one outcome per record, in the same order."""
    if not records:
        return []
    await repository.lock_traces(session, _trace_rows(project_id, records, now))
    extra = {"project_id": project_id, "ingested_at": now}
    spans = [record for record in records if isinstance(record, NewSpan)]
    events = [record for record in records if isinstance(record, NewEvent)]
    new_spans = await repository.insert_spans(session, _rows(spans, extra)) if spans else set()
    new_events = await repository.insert_events(session, _rows(events, extra)) if events else set()
    skipped = {s.event_id for s in spans if (s.event_id, s.span_id) not in new_spans}
    stored = await repository.stored_span_events(session, project_id, skipped) if skipped else set()
    outcomes = _outcomes(records, new_spans, new_events, stored)
    accepted = [
        record
        for record, outcome in zip(records, outcomes, strict=True)
        if outcome is Outcome.ACCEPTED
    ]
    await _update_traces(session, project_id, records, accepted)
    return outcomes


def _rows(records: Sequence[NewSpan | NewEvent], extra: dict[str, Any]) -> list[dict[str, Any]]:
    return [{f.name: getattr(r, f.name) for f in fields(r)} | extra for r in records]


def _by_trace[T: (NewSpan, NewSpan | NewEvent)](records: Sequence[T]) -> dict[str, list[T]]:
    """Records per trace, sorted by trace ID: the lock order of concurrent batches."""
    groups: defaultdict[str, list[T]] = defaultdict(list)
    for record in records:
        groups[record.trace_id].append(record)
    return dict(sorted(groups.items()))


def _trace_rows(
    project_id: uuid.UUID, records: Sequence[NewSpan | NewEvent], now: datetime
) -> list[dict[str, Any]]:
    """Traces as they look before any span is added. Their first span replaces the times."""
    rows = []
    for trace_id, group in _by_trace(records).items():
        start = min(r.start_time if isinstance(r, NewSpan) else r.timestamp for r in group)
        rows.append(
            {
                "project_id": project_id,
                "trace_id": trace_id,
                "status": INCOMPLETE,
                "start_time": start,
                "end_time": start,
                "duration_ms": 0.0,
                "created_at": now,
                "updated_at": now,
            }
        )
    return rows


def _outcomes(
    records: Sequence[NewSpan | NewEvent],
    new_spans: set[tuple[uuid.UUID, str]],
    new_events: set[uuid.UUID],
    stored: set[uuid.UUID],
) -> list[Outcome]:
    outcomes = []
    seen: set[object] = set()  # a record repeated in the batch is accepted once
    for record in records:
        if isinstance(record, NewSpan):
            key: object = (record.event_id, record.span_id)
            is_new, is_known = key in new_spans, record.event_id in stored
        else:
            key = record.event_id
            is_new, is_known = key in new_events, True
        if is_new:
            outcomes.append(Outcome.DUPLICATE if key in seen else Outcome.ACCEPTED)
            seen.add(key)
        else:
            outcomes.append(Outcome.DUPLICATE if is_known else Outcome.CONFLICT)
    return outcomes


async def _update_traces(
    session: AsyncSession,
    project_id: uuid.UUID,
    records: Sequence[NewSpan | NewEvent],
    accepted: Sequence[NewSpan | NewEvent],
) -> None:
    spans = _by_trace([record for record in accepted if isinstance(record, NewSpan)])
    if spans:
        await repository.add_to_traces(
            session,
            [
                {"key_project_id": project_id, "key_trace_id": trace_id} | _changes(group)
                for trace_id, group in spans.items()
            ],
        )
    unused = {record.trace_id for record in records} - {record.trace_id for record in accepted}
    if unused:
        await repository.delete_empty_traces(session, project_id, unused)


def _changes(spans: Sequence[NewSpan]) -> dict[str, Any]:
    """What the new spans of one trace add to it. Only ``llm`` spans carry usage and cost."""
    calls = [span for span in spans if span.kind == "llm"]
    roots = [span for span in spans if span.parent_span_id is None]
    root = min(roots, key=lambda span: span.start_time) if roots else None
    changes = {
        "span_count": len(spans),
        "llm_call_count": len(calls),
        "error_count": sum(span.status == "error" for span in spans),
        "usage_unknown_count": sum(
            call.input_tokens is None or call.output_tokens is None for call in calls
        ),
        "input_tokens": sum(call.input_tokens or 0 for call in calls),
        "output_tokens": sum(call.output_tokens or 0 for call in calls),
        "cached_input_tokens": sum(call.cached_input_tokens or 0 for call in calls),
        "reasoning_tokens": sum(call.reasoning_tokens or 0 for call in calls),
        "cost_amount": sum((call.cost_amount or Decimal(0) for call in calls), Decimal(0)),
        "cost_unavailable_count": sum(call.cost_amount is None for call in calls),
        "cost_estimated_count": sum(call.cost_source == "estimated" for call in calls),
        "start_time": min(span.start_time for span in spans),
        "end_time": max(span.end_time for span in spans),
        "root_span_id": root and root.span_id,
        "name": root and root.name,
        "agent_name": root and root.agent_name,
        "workflow_name": root and root.workflow_name,
        "environment": root and root.environment,
        "status": root.status if root else INCOMPLETE,
        "metadata": root.metadata if root else {},
        "duration_ms": root and root.duration_ms,
    }
    return {f"new_{column}": value for column, value in changes.items()}
