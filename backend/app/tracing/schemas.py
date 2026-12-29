"""Traces as the API shows them (API_CONTRACTS §7). Unknown values are ``None``, never zero."""

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from app.core.timestamps import UtcTimestamp
from app.core.totals import Cost, Tokens
from app.tracing.models import TraceRow


class TraceSummary(BaseModel):
    trace_id: str
    name: str | None
    status: str
    agent_name: str | None
    workflow_name: str | None
    environment: str | None
    start_time: UtcTimestamp
    duration_ms: float
    span_count: int
    llm_call_count: int
    error_count: int
    providers: list[str]
    tokens: Tokens
    cost: Cost


class TraceDetail(TraceSummary):
    root_span_id: str | None
    metadata: dict[str, Any]


class TracePage(BaseModel):
    data: list[TraceSummary]
    next_cursor: str | None
    has_more: bool


def _tokens(row: TraceRow) -> Tokens:
    all_unknown = row.usage_unknown_count == row.llm_call_count > 0

    def known(total: int) -> int | None:
        return None if all_unknown and total == 0 else total

    return Tokens(
        input=known(row.input_tokens),
        output=known(row.output_tokens),
        cached_input=known(row.cached_input_tokens),
        reasoning=known(row.reasoning_tokens),
        unknown_count=row.usage_unknown_count,
    )


def _cost(row: TraceRow) -> Cost:
    all_unavailable = row.cost_unavailable_count == row.llm_call_count > 0
    return Cost(
        amount=None if all_unavailable else row.cost_amount,
        currency=row.cost_currency,
        unavailable_count=row.cost_unavailable_count,
        estimated_count=row.cost_estimated_count,
        complete=row.cost_unavailable_count == 0,
    )


def _summary_fields(row: TraceRow, providers: Sequence[str]) -> dict[str, Any]:
    copied = (
        "trace_id", "name", "status", "agent_name", "workflow_name", "environment", "start_time",
        "duration_ms", "span_count", "llm_call_count", "error_count",
    )  # fmt: skip
    return {
        **{name: getattr(row, name) for name in copied},
        "providers": list(providers),
        "tokens": _tokens(row),
        "cost": _cost(row),
    }


def to_summary(row: TraceRow, providers: Sequence[str]) -> TraceSummary:
    return TraceSummary(**_summary_fields(row, providers))


def to_detail(row: TraceRow, providers: Sequence[str]) -> TraceDetail:
    return TraceDetail(
        **_summary_fields(row, providers),
        root_span_id=row.root_span_id,
        metadata=row.trace_metadata,
    )
