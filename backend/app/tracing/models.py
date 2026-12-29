"""ORM models of the telemetry tables. Used only by ``app.tracing.repository``."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, DateTime, Numeric
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

_MONEY = Numeric(20, 10)
_TIMESTAMP = DateTime(timezone=True)
_NULLABLE_JSON = JSONB(none_as_null=True)


class TraceRow(Base):
    __tablename__ = "traces"

    project_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    trace_id: Mapped[str] = mapped_column(primary_key=True)
    root_span_id: Mapped[str | None]
    name: Mapped[str | None]
    agent_name: Mapped[str | None]
    workflow_name: Mapped[str | None]
    environment: Mapped[str | None]
    status: Mapped[str]
    start_time: Mapped[datetime] = mapped_column(_TIMESTAMP)
    end_time: Mapped[datetime] = mapped_column(_TIMESTAMP)
    duration_ms: Mapped[float]
    span_count: Mapped[int]
    llm_call_count: Mapped[int]
    error_count: Mapped[int]
    usage_unknown_count: Mapped[int]
    input_tokens: Mapped[int] = mapped_column(BigInteger)
    output_tokens: Mapped[int] = mapped_column(BigInteger)
    cached_input_tokens: Mapped[int] = mapped_column(BigInteger)
    reasoning_tokens: Mapped[int] = mapped_column(BigInteger)
    cost_amount: Mapped[Decimal] = mapped_column(_MONEY)
    cost_currency: Mapped[str]
    cost_unavailable_count: Mapped[int]
    cost_estimated_count: Mapped[int]
    trace_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB)
    created_at: Mapped[datetime] = mapped_column(_TIMESTAMP)
    updated_at: Mapped[datetime] = mapped_column(_TIMESTAMP)


class SpanRow(Base):
    __tablename__ = "spans"

    project_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    span_id: Mapped[str] = mapped_column(primary_key=True)
    trace_id: Mapped[str]
    parent_span_id: Mapped[str | None]
    event_id: Mapped[uuid.UUID]
    kind: Mapped[str]
    name: Mapped[str]
    agent_name: Mapped[str | None]
    workflow_name: Mapped[str | None]
    environment: Mapped[str | None]
    status: Mapped[str]
    error_type: Mapped[str | None]
    error_message: Mapped[str | None]
    start_time: Mapped[datetime] = mapped_column(_TIMESTAMP)
    end_time: Mapped[datetime] = mapped_column(_TIMESTAMP)
    duration_ms: Mapped[float]
    provider: Mapped[str | None]
    model: Mapped[str | None]
    input_tokens: Mapped[int | None] = mapped_column(BigInteger)
    output_tokens: Mapped[int | None] = mapped_column(BigInteger)
    cached_input_tokens: Mapped[int | None] = mapped_column(BigInteger)
    cache_write_input_tokens: Mapped[int | None] = mapped_column(BigInteger)
    reasoning_tokens: Mapped[int | None] = mapped_column(BigInteger)
    usage_details: Mapped[dict[str, Any] | None] = mapped_column(_NULLABLE_JSON)
    cost_amount: Mapped[Decimal | None] = mapped_column(_MONEY)
    cost_currency: Mapped[str | None]
    cost_source: Mapped[str | None]
    cost_reason: Mapped[str | None]
    cost_method: Mapped[str | None]
    pricing_record_id: Mapped[uuid.UUID | None]
    span_metadata: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB)
    content: Mapped[dict[str, Any] | None] = mapped_column(_NULLABLE_JSON)
    sdk_name: Mapped[str]
    sdk_version: Mapped[str]
    ingested_at: Mapped[datetime] = mapped_column(_TIMESTAMP)


class SpanEventRow(Base):
    __tablename__ = "span_events"

    project_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    event_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    trace_id: Mapped[str]
    span_id: Mapped[str | None]
    name: Mapped[str]
    timestamp: Mapped[datetime] = mapped_column(_TIMESTAMP)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB)
    ingested_at: Mapped[datetime] = mapped_column(_TIMESTAMP)
