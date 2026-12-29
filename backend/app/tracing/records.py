"""What ingestion hands over to be stored."""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any


@dataclass(frozen=True, slots=True, kw_only=True)
class NewSpan:
    """A validated span with its cost. ``None`` means unknown, never zero."""

    event_id: uuid.UUID
    trace_id: str
    span_id: str
    parent_span_id: str | None
    kind: str
    name: str
    status: str
    start_time: datetime
    end_time: datetime
    duration_ms: float
    sdk_name: str
    sdk_version: str
    agent_name: str | None = None
    workflow_name: str | None = None
    environment: str | None = None
    error_type: str | None = None
    error_message: str | None = None
    provider: str | None = None
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    cache_write_input_tokens: int | None = None
    reasoning_tokens: int | None = None
    usage_details: Mapping[str, Any] | None = None
    cost_amount: Decimal | None = None
    cost_currency: str | None = None
    cost_source: str | None = None
    cost_reason: str | None = None
    cost_method: str | None = None
    pricing_record_id: uuid.UUID | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)
    content: Mapping[str, Any] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class NewEvent:
    event_id: uuid.UUID
    trace_id: str
    span_id: str | None
    name: str
    timestamp: datetime
    attributes: Mapping[str, Any]
