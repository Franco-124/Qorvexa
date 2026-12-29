"""Turns a request body into valid records plus one rejection per invalid one (EVENT_SCHEMA §5)."""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from pydantic import TypeAdapter, ValidationError
from pydantic_core import from_json

from app.core.errors import ApiError, ErrorCode, ErrorDetail
from app.ingestion.records import (
    MAX_RECORDS_PER_BATCH,
    Batch,
    EventRecord,
    Record,
    SdkInfo,
    SpanRecord,
)

MAX_AGE = timedelta(days=30)
MAX_FUTURE = timedelta(minutes=10)
_UUID_LENGTH = 36

RejectionCode = Literal["validation_error", "conflict", "timestamp_out_of_range"]
_RECORD: TypeAdapter[SpanRecord | EventRecord] = TypeAdapter(Record)


@dataclass(frozen=True, slots=True)
class IndexedRecord:
    """A valid record and its position in the request."""

    index: int
    record: SpanRecord | EventRecord


@dataclass(frozen=True, slots=True)
class Rejection:
    index: int
    event_id: str | None
    code: RejectionCode
    message: str


@dataclass(frozen=True, slots=True)
class ValidatedBatch:
    sdk: SdkInfo
    records: list[IndexedRecord]
    rejected: list[Rejection]


class _RecordError(Exception):
    def __init__(self, code: RejectionCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def parse_batch(body: bytes, now: datetime) -> ValidatedBatch:
    """Validate a request body. Raises ``ApiError`` only when the envelope itself is invalid."""
    envelope = _parse_envelope(body)
    records: list[IndexedRecord] = []
    rejected: list[Rejection] = []
    for index, raw in enumerate(envelope.records):
        try:
            records.append(IndexedRecord(index, _parse_record(raw, now)))
        except _RecordError as exc:
            rejected.append(Rejection(index, _event_id(raw), exc.code, exc.message))
    return ValidatedBatch(envelope.sdk, records, rejected)


def _parse_envelope(body: bytes) -> Batch:
    try:
        raw = from_json(body, allow_inf_nan=False)
    except ValueError:
        raise ApiError(ErrorCode.BAD_REQUEST, "Request body is not valid JSON.") from None
    records = raw.get("records") if isinstance(raw, dict) else None
    if isinstance(records, list) and len(records) > MAX_RECORDS_PER_BATCH:
        raise ApiError(
            ErrorCode.PAYLOAD_TOO_LARGE,
            f"A batch holds at most {MAX_RECORDS_PER_BATCH} records.",
        )
    try:
        return Batch.model_validate(raw)
    except ValidationError as exc:
        details = [
            ErrorDetail(field=".".join(map(str, error["loc"])), issue=error["msg"])
            for error in exc.errors(include_url=False, include_input=False)
        ]
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Request validation failed.", details) from None


def _parse_record(raw: object, now: datetime) -> SpanRecord | EventRecord:
    try:
        record = _RECORD.validate_python(_storable(raw))
    except ValidationError as exc:
        raise _RecordError("validation_error", _describe(exc)) from None
    if isinstance(record, SpanRecord):
        _check_span(record)
        _check_window("start_time", record.start_time, now)
    else:
        _check_window("timestamp", record.timestamp, now)
    return record


def _storable(value: object) -> object:
    """A copy PostgreSQL can store: no NUL characters. Numbers beyond a double are rejected."""
    if isinstance(value, str):
        return value.replace("\x00", "\ufffd")
    if isinstance(value, list):
        return [_storable(item) for item in value]
    if isinstance(value, dict):
        return {_storable(key): _storable(item) for key, item in value.items()}
    if isinstance(value, float) and not math.isfinite(value):
        raise _RecordError("validation_error", "record: contains a number that is out of range")
    return value


def _describe(exc: ValidationError) -> str:
    """``field: rule`` for the first error. Never the value, which can be private."""
    error = exc.errors(include_url=False, include_input=False)[0]
    location = [str(part) for part in error["loc"]]
    if error["type"].startswith("union_tag"):
        return "event_type: must be 'span' or 'event'"
    # The first part is the record type that the discriminator chose.
    return f"{'.'.join(location[1:]) or 'record'}: {error['msg']}"


def _check_span(span: SpanRecord) -> None:
    """The rules that involve more than one field."""
    problem = None
    if span.parent_span_id == span.span_id:
        problem = "parent_span_id: must differ from span_id"
    elif span.end_time < span.start_time:
        problem = "end_time: must not be before start_time"
    elif span.status == "error" and span.error is None:
        problem = "error: is required when status is error"
    elif span.kind == "llm" and span.llm is None:
        problem = "llm: is required when kind is llm"
    elif span.kind != "llm" and span.llm is not None:
        problem = "llm: is only allowed when kind is llm"
    if problem is not None:
        raise _RecordError("validation_error", problem)


def _check_window(field: str, value: datetime, now: datetime) -> None:
    if not now - MAX_AGE <= value <= now + MAX_FUTURE:
        raise _RecordError(
            "timestamp_out_of_range",
            f"{field}: must be within the last {MAX_AGE.days} days "
            f"and at most {MAX_FUTURE.seconds // 60} minutes in the future",
        )


def _event_id(raw: object) -> str | None:
    """The ID as sent, so the client can find its record, if it can be one."""
    event_id = raw.get("event_id") if isinstance(raw, dict) else None
    return event_id if isinstance(event_id, str) and len(event_id) == _UUID_LENGTH else None
