"""The wire format v1 as Pydantic models (EVENT_SCHEMA §1-§4).

Error messages never contain input values, which can be private.
Unknown fields are ignored, so older backends accept newer SDKs.
"""

import re
import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    WithJsonSchema,
    model_validator,
)
from pydantic_core import PydanticCustomError, to_json

MAX_RECORDS_PER_BATCH = 500
MAX_METADATA_KEYS = 64
MAX_METADATA_KEY_CHARS = 64
MAX_METADATA_BYTES = 16 * 1024
MAX_USAGE_DETAILS_BYTES = 4 * 1024
MAX_ERROR_MESSAGE_CHARS = 2048
MAX_DURATION_MS = 7 * 24 * 60 * 60 * 1000
# Far above any real call; they keep the totals of a trace within their database columns.
MAX_TOKENS = 10**9
MAX_COST = Decimal(10**6)
COST_SCALE = Decimal("1E-10")  # what the database keeps, so that totals match their spans

_UUID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
_RFC3339_UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,9})?(Z|\+00:00)", re.ASCII)


def _error(message: str) -> PydanticCustomError:
    return PydanticCustomError("wire_format", message)


def _parse_uuid(value: object) -> uuid.UUID:
    if not isinstance(value, str) or not _UUID.fullmatch(value):
        raise _error("must be a UUID")
    parsed = uuid.UUID(value)
    if parsed.int == 0:
        raise _error("must not be the nil UUID")
    return parsed


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str) or not _RFC3339_UTC.fullmatch(value):
        raise _error("must be an RFC 3339 timestamp in UTC")
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except ValueError:
        raise _error("must be an RFC 3339 timestamp in UTC") from None


def _parse_amount(value: object) -> Decimal:
    try:
        amount = Decimal(value) if isinstance(value, str) else None
    except InvalidOperation:
        amount = None
    if amount is None or not amount.is_finite() or not 0 <= amount < MAX_COST:
        raise _error("must be a non-negative decimal string")
    return amount.quantize(COST_SCALE, rounding=ROUND_HALF_UP)


def _not_all_zeros(value: str) -> str:
    if not value.strip("0"):
        raise _error("must not be all zeros")
    return value


def _lowercase(value: str) -> str:
    if value != value.lower():
        raise _error("must be lowercase")
    return value


def _check_metadata(value: object) -> object:
    """Checked as a whole, so that errors name ``metadata`` and not the developer's keys."""
    if not isinstance(value, dict) or len(value) > MAX_METADATA_KEYS:
        raise _error(f"must be an object with at most {MAX_METADATA_KEYS} keys")
    if any(not 1 <= len(key) <= MAX_METADATA_KEY_CHARS for key in value):
        raise _error(f"keys must have 1-{MAX_METADATA_KEY_CHARS} characters")
    if any(isinstance(item, dict | list) for item in value.values()):
        raise _error("values must be strings, numbers, booleans or null")
    if len(to_json(value)) > MAX_METADATA_BYTES:
        raise _error(f"must not exceed {MAX_METADATA_BYTES} bytes of JSON")
    return value


def _check_details(value: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if len(to_json(value)) > MAX_USAGE_DETAILS_BYTES:
        raise _error(f"must not exceed {MAX_USAGE_DETAILS_BYTES} bytes of JSON")
    return value


def _text(max_length: int, pattern: str | None = None) -> StringConstraints:
    return StringConstraints(min_length=1, max_length=max_length, pattern=pattern)


def _hex_id(length: int) -> WithJsonSchema:
    return WithJsonSchema({"type": "string", "pattern": f"^(?!0+$)[0-9a-f]{{{length}}}$"})


EventId = Annotated[uuid.UUID, BeforeValidator(_parse_uuid)]
TraceId = Annotated[
    str, StringConstraints(pattern=r"^[0-9a-f]{32}$"), AfterValidator(_not_all_zeros), _hex_id(32)
]
SpanId = Annotated[
    str, StringConstraints(pattern=r"^[0-9a-f]{16}$"), AfterValidator(_not_all_zeros), _hex_id(16)
]
Timestamp = Annotated[datetime, BeforeValidator(_parse_timestamp)]
Name = Annotated[str, _text(256)]
Label = Annotated[str, _text(128)]
Metadata = Annotated[
    dict[str, str | int | float | bool | None],
    BeforeValidator(_check_metadata),
    WithJsonSchema(
        {
            "type": "object",
            "maxProperties": MAX_METADATA_KEYS,
            "propertyNames": {"minLength": 1, "maxLength": MAX_METADATA_KEY_CHARS},
            "additionalProperties": {"type": ["string", "number", "boolean", "null"]},
        }
    ),
]
TokenCount = Annotated[int, Field(strict=True, ge=0, le=MAX_TOKENS)]


class WireModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")


class SdkInfo(WireModel):
    name: Annotated[str, _text(32)]
    version: Annotated[str, _text(32)]


class SpanError(WireModel):
    type: Label
    # Longer messages are cut, not rejected.
    message: Annotated[str, AfterValidator(lambda text: text[:MAX_ERROR_MESSAGE_CHARS])] | None


class Usage(WireModel):
    """Normalized token usage. ``None`` means unknown, never zero (ADR 0004)."""

    input_tokens: TokenCount | None = None
    output_tokens: TokenCount | None = None
    cached_input_tokens: TokenCount | None = None
    cache_write_input_tokens: TokenCount | None = None
    reasoning_tokens: TokenCount | None = None
    details: Annotated[dict[str, JsonValue], AfterValidator(_check_details)] | None = None

    @model_validator(mode="after")
    def _subsets_fit(self) -> Self:
        cached = (self.cached_input_tokens or 0) + (self.cache_write_input_tokens or 0)
        if self.input_tokens is not None and cached > self.input_tokens:
            raise _error("cached and cache-write tokens must not exceed input_tokens")
        if self.output_tokens is not None and (self.reasoning_tokens or 0) > self.output_tokens:
            raise _error("reasoning_tokens must not exceed output_tokens")
        return self


class ReportedCost(WireModel):
    amount: Annotated[
        Decimal,
        BeforeValidator(_parse_amount),
        WithJsonSchema({"type": "string", "description": "Decimal, from 0 to less than 10^6."}),
    ]
    currency: Literal["USD"]  # the only one of the MVP: totals cannot mix currencies


class Llm(WireModel):
    provider: Annotated[str, _text(64), AfterValidator(_lowercase)]
    model: Label
    usage: Usage | None
    reported_cost: ReportedCost | None = None


class Content(WireModel):
    """Captured input and output: any JSON. Stored only with the double opt-in (ADR 0008)."""

    input: JsonValue = None
    output: JsonValue = None


class SpanRecord(WireModel):
    event_type: Literal["span"]
    event_id: EventId
    trace_id: TraceId
    span_id: SpanId
    parent_span_id: SpanId | None
    kind: Literal["trace", "agent", "workflow", "llm", "tool", "retrieval", "custom"]
    name: Name
    start_time: Timestamp
    end_time: Timestamp
    duration_ms: Annotated[float, Field(strict=True, ge=0, le=MAX_DURATION_MS)]
    status: Literal["success", "error"]
    error: SpanError | None
    agent_name: Label | None = None
    workflow_name: Label | None = None
    environment: Annotated[str, _text(64, r"^[A-Za-z0-9_.-]+$")] | None = None
    llm: Llm | None = None
    metadata: Metadata = Field(default_factory=dict)
    content: Content | None = None


class EventRecord(WireModel):
    event_type: Literal["event"]
    event_id: EventId
    trace_id: TraceId
    span_id: SpanId | None
    name: Name
    timestamp: Timestamp
    attributes: Metadata = Field(default_factory=dict)


Record = Annotated[SpanRecord | EventRecord, Field(discriminator="event_type")]


class Batch(WireModel):
    """The envelope. Records are checked one by one, so a bad one does not fail the others."""

    schema_version: Annotated[int, Field(strict=True, ge=1, le=1)]
    sdk: SdkInfo
    records: Annotated[list[JsonValue], Field(min_length=1)]
