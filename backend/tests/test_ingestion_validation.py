"""Validation of ingestion batches (EVENT_SCHEMA): its examples pass, every broken rule fails."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.errors import ApiError, ErrorCode
from app.ingestion.records import EventRecord, SpanRecord
from app.ingestion.validation import ValidatedBatch, parse_batch
from tests.wire import BATCH, EVENT, MISSING, SPAN, with_value

NOW = datetime(2026, 12, 15, 12, 1, tzinfo=UTC)


def _parse(*records: object, **envelope: object) -> ValidatedBatch:
    return parse_batch(json.dumps({**BATCH, "records": records, **envelope}).encode(), NOW)


def _at(delta: timedelta) -> str:
    return (NOW + delta).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def test_the_documented_examples_are_accepted() -> None:
    minimal = parse_batch(json.dumps(BATCH).encode(), NOW)
    single = _parse(SPAN, EVENT)

    assert (len(minimal.records), minimal.rejected) == (2, [])
    assert (minimal.sdk.name, minimal.sdk.version) == ("qorvexa-python", "0.1.0")
    span, event = (item.record for item in single.records)
    assert isinstance(span, SpanRecord)
    assert isinstance(event, EventRecord)
    assert span.start_time == datetime(2026, 12, 15, 12, 0, 1, tzinfo=UTC)
    assert span.llm is not None
    assert span.llm.usage is not None
    assert span.llm.usage.cache_write_input_tokens is None
    assert span.llm.usage.reasoning_tokens == 0
    assert event.attributes == {"key_prefix": "faq"}


LONG_METADATA = {f"k{i}": "x" * 1000 for i in range(17)}
BROKEN_SPANS: list[tuple[str, object, str]] = [
    ("event_type", "metric", "event_type"),
    ("event_type", MISSING, "event_type"),
    ("event_id", "not-a-uuid", "event_id"),
    ("event_id", "00000000-0000-0000-0000-000000000000", "event_id"),
    ("trace_id", "4BF92F3577B34DA6A3CE929D0E0E4736", "trace_id"),
    ("trace_id", "0" * 32, "trace_id"),
    ("span_id", "00f067aa0ba902b", "span_id"),
    ("span_id", "0" * 16, "span_id"),
    ("parent_span_id", MISSING, "parent_span_id"),
    ("parent_span_id", SPAN["span_id"], "parent_span_id"),
    ("kind", "chain", "kind"),
    ("name", "", "name"),
    ("name", "x" * 257, "name"),
    ("start_time", 1765800000, "start_time"),
    ("start_time", "2026-12-15T12:00:01", "start_time"),
    ("start_time", "2026-12-15T12:00:01+02:00", "start_time"),
    ("start_time", "2026-13-15T12:00:01Z", "start_time"),
    ("end_time", "2026-12-15T12:00:00Z", "end_time"),
    ("duration_ms", -1, "duration_ms"),
    ("duration_ms", 7 * 86_400_000 + 1, "duration_ms"),
    ("duration_ms", "1250", "duration_ms"),
    ("status", "ok", "status"),
    ("status", "error", "error"),
    ("error", MISSING, "error"),
    ("error", {"type": "", "message": "x"}, "error.type"),
    ("agent_name", "", "agent_name"),
    ("workflow_name", "x" * 129, "workflow_name"),
    ("environment", "pre prod", "environment"),
    ("llm", None, "llm"),
    ("kind", "tool", "llm"),
    ("llm.provider", "OpenAI", "llm.provider"),
    ("llm.model", "", "llm.model"),
    ("llm.usage", MISSING, "llm.usage"),
    ("llm.usage.input_tokens", -1, "llm.usage.input_tokens"),
    ("llm.usage.input_tokens", 1.5, "llm.usage.input_tokens"),
    ("llm.usage.input_tokens", True, "llm.usage.input_tokens"),
    ("llm.usage.input_tokens", 10**13, "llm.usage.input_tokens"),
    ("llm.usage.input_tokens", 199, "llm.usage"),
    ("llm.usage.reasoning_tokens", 501, "llm.usage"),
    ("llm.usage.details", {"x": "y" * 4096}, "llm.usage.details"),
    ("llm.reported_cost", {"amount": 0.1, "currency": "USD"}, "llm.reported_cost.amount"),
    ("llm.reported_cost", {"amount": "-1", "currency": "USD"}, "llm.reported_cost.amount"),
    ("llm.reported_cost", {"amount": "NaN", "currency": "USD"}, "llm.reported_cost.amount"),
    ("llm.reported_cost", {"amount": "1e10", "currency": "USD"}, "llm.reported_cost.amount"),
    ("llm.reported_cost", {"amount": "1", "currency": "EUR"}, "llm.reported_cost.currency"),
    ("metadata", {f"k{i}": 1 for i in range(65)}, "metadata"),
    ("metadata", {"": 1}, "metadata"),
    ("metadata", {"k" * 65: 1}, "metadata"),
    ("metadata", {"nested": {}}, "metadata"),
    ("metadata", LONG_METADATA, "metadata"),
    ("content", "text", "content"),
]


@pytest.mark.parametrize(("path", "value", "field"), BROKEN_SPANS)
def test_every_broken_span_rule_is_rejected(path: str, value: object, field: str) -> None:
    result = _parse(EVENT, with_value(SPAN, path, value))

    assert [item.index for item in result.records] == [0]
    (rejection,) = result.rejected
    assert (rejection.index, rejection.code) == (1, "validation_error")
    assert rejection.message.split(":")[0] == field


@pytest.mark.parametrize(
    ("path", "value", "field"),
    [
        ("event_id", MISSING, "event_id"),
        ("trace_id", "xyz", "trace_id"),
        ("span_id", MISSING, "span_id"),
        ("name", "", "name"),
        ("timestamp", "yesterday", "timestamp"),
        ("attributes", {"list": []}, "attributes"),
    ],
)
def test_every_broken_event_rule_is_rejected(path: str, value: object, field: str) -> None:
    (rejection,) = _parse(with_value(EVENT, path, value)).rejected

    assert rejection.message.split(":")[0] == field


@pytest.mark.parametrize(
    ("delta", "accepted"),
    [
        (timedelta(days=-30), True),
        (timedelta(days=-30, seconds=-1), False),
        (timedelta(minutes=10), True),
        (timedelta(minutes=10, seconds=1), False),
    ],
)
def test_timestamps_outside_the_window_have_their_own_code(
    delta: timedelta, accepted: bool
) -> None:
    late = with_value(SPAN, "end_time", _at(delta + timedelta(seconds=1)))

    result = _parse(
        with_value(late, "start_time", _at(delta)), with_value(EVENT, "timestamp", _at(delta))
    )

    codes = [item.code for item in result.rejected]
    assert codes == ([] if accepted else ["timestamp_out_of_range"] * 2)


def test_rejections_name_the_event_but_never_echo_values() -> None:
    secret = "sk-secret-value"

    result = _parse(with_value(SPAN, "kind", secret), {"event_id": secret * 9}, secret, None)

    assert [item.event_id for item in result.rejected] == [SPAN["event_id"], None, None, None]
    assert secret not in " ".join(item.message for item in result.rejected)


def test_lenient_rules() -> None:
    """What the contract allows: unknown fields, long error messages, any sent project_id."""
    error = {"type": "TimeoutError", "message": "m" * 3000}
    span = {**SPAN, "status": "error", "error": error, "project_id": "other", "future": 1}
    small_cost = with_value(SPAN, "llm.reported_cost", {"amount": "1E-7", "currency": "USD"})

    first, second = (item.record for item in _parse(span, small_cost).records)

    assert isinstance(first, SpanRecord)
    assert first.error is not None
    assert first.error.message == "m" * 2048
    assert not {"project_id", "future"} & set(first.model_dump())
    assert isinstance(second, SpanRecord)
    assert second.llm is not None
    assert second.llm.reported_cost is not None
    assert second.llm.reported_cost.amount == Decimal("1E-7")


def test_nul_characters_are_replaced_because_postgresql_cannot_store_them() -> None:
    content = {"input": [{"te\u0000xt": "a\u0000b"}], "output": None}

    (item,) = _parse({**SPAN, "name": "n\u0000", "content": content}).records

    assert isinstance(item.record, SpanRecord)
    assert item.record.name == "n\ufffd"
    assert item.record.content is not None
    assert item.record.content.input == [{"te\ufffdxt": "a\ufffdb"}]


def test_numbers_that_overflow_are_rejected_wherever_they_are() -> None:
    body = json.dumps({**BATCH, "records": [{**SPAN, "content": {"input": 7e99}}, EVENT]})

    result = parse_batch(body.replace("7e+99", "7e999").encode(), NOW)

    assert [(item.index, item.code) for item in result.rejected] == [(0, "validation_error")]


@pytest.mark.parametrize(
    ("envelope", "field"),
    [
        ({"schema_version": 2}, "schema_version"),
        ({"schema_version": "1"}, "schema_version"),
        ({"schema_version": True}, "schema_version"),
        ({"sdk": None}, "sdk"),
        ({"sdk": {"name": "", "version": "1"}}, "sdk.name"),
        ({"sdk": {"name": "x", "version": "1" * 33}}, "sdk.version"),
        ({"records": []}, "records"),
        ({"records": {}}, "records"),
    ],
)
def test_an_invalid_envelope_fails_the_request(envelope: dict[str, object], field: str) -> None:
    with pytest.raises(ApiError) as caught:
        parse_batch(json.dumps({**BATCH, **envelope}).encode(), NOW)

    assert caught.value.code == ErrorCode.VALIDATION_ERROR
    assert [detail.field for detail in caught.value.details] == [field]


def test_more_than_500_records_are_too_large() -> None:
    assert len(_parse(*[EVENT] * 500).records) == 500

    with pytest.raises(ApiError) as caught:
        _parse(*[EVENT] * 501)

    assert caught.value.code == ErrorCode.PAYLOAD_TOO_LARGE


@pytest.mark.parametrize("body", [b"", b"{", b"\xff", b'{"a": NaN}', b"[" * 5000, b'"\\ud800"'])
def test_malformed_json_is_a_bad_request(body: bytes) -> None:
    with pytest.raises(ApiError) as caught:
        parse_batch(body, NOW)

    assert caught.value.code == ErrorCode.BAD_REQUEST


def test_a_body_that_is_not_an_object_is_invalid() -> None:
    with pytest.raises(ApiError) as caught:
        parse_batch(b"[]", NOW)

    assert caught.value.code == ErrorCode.VALIDATION_ERROR
