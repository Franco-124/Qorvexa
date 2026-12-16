"""Identifier generation and W3C ``traceparent`` handling (ADR 0003)."""

import re
import time
import uuid

import pytest

from qorvexa.ids import (
    TraceParent,
    format_traceparent,
    is_valid_span_id,
    is_valid_trace_id,
    new_event_id,
    new_span_id,
    new_trace_id,
    parse_traceparent,
)

TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"
SPAN_ID = "00f067aa0ba902b7"


def test_trace_and_span_ids_are_lowercase_hex_of_w3c_length() -> None:
    assert re.fullmatch(r"[0-9a-f]{32}", new_trace_id())
    assert re.fullmatch(r"[0-9a-f]{16}", new_span_id())


def test_ids_are_unique() -> None:
    assert len({new_trace_id() for _ in range(1000)}) == 1000
    assert len({new_span_id() for _ in range(1000)}) == 1000
    assert len({new_event_id() for _ in range(1000)}) == 1000


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (TRACE_ID, True),
        ("0" * 32, False),
        (TRACE_ID.upper(), False),
        (TRACE_ID[:-1], False),
        ("g" * 32, False),
    ],
)
def test_trace_id_validation(value: str, expected: bool) -> None:
    assert is_valid_trace_id(value) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(SPAN_ID, True), ("0" * 16, False), (SPAN_ID + "0", False), (SPAN_ID.upper(), False)],
)
def test_span_id_validation(value: str, expected: bool) -> None:
    assert is_valid_span_id(value) is expected


def test_event_id_is_uuid_version_7_with_rfc_variant() -> None:
    parsed = uuid.UUID(new_event_id())

    assert parsed.version == 7
    assert parsed.variant == uuid.RFC_4122


def test_event_id_embeds_current_unix_milliseconds() -> None:
    before = time.time_ns() // 1_000_000
    event_id = uuid.UUID(new_event_id())
    after = time.time_ns() // 1_000_000

    assert before <= event_id.int >> 80 <= after


def test_event_ids_sort_by_creation_time_across_milliseconds() -> None:
    first = new_event_id()
    time.sleep(0.002)
    second = new_event_id()

    assert first < second


def test_traceparent_round_trip() -> None:
    header = format_traceparent(TRACE_ID, SPAN_ID)

    assert header == f"00-{TRACE_ID}-{SPAN_ID}-01"
    assert parse_traceparent(header) == TraceParent(TRACE_ID, SPAN_ID, sampled=True)


def test_traceparent_parse_tolerates_whitespace_and_unsampled_flag() -> None:
    parsed = parse_traceparent(f"  00-{TRACE_ID}-{SPAN_ID}-00 ")

    assert parsed == TraceParent(TRACE_ID, SPAN_ID, sampled=False)


def test_traceparent_parse_accepts_future_version_with_extra_fields() -> None:
    parsed = parse_traceparent(f"cc-{TRACE_ID}-{SPAN_ID}-01-future")

    assert parsed == TraceParent(TRACE_ID, SPAN_ID, sampled=True)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "garbage",
        f"00-{TRACE_ID}-{SPAN_ID}",
        f"00-{TRACE_ID}-{SPAN_ID}-01-extra",
        f"ff-{TRACE_ID}-{SPAN_ID}-01",
        f"0g-{TRACE_ID}-{SPAN_ID}-01",
        f"00-{'0' * 32}-{SPAN_ID}-01",
        f"00-{TRACE_ID}-{'0' * 16}-01",
        f"00-{TRACE_ID.upper()}-{SPAN_ID}-01",
        f"00-{TRACE_ID}-{SPAN_ID}-zz",
        f"cc-{TRACE_ID}-{SPAN_ID}-01future",
    ],
)
def test_invalid_traceparent_returns_none(value: str) -> None:
    assert parse_traceparent(value) is None


def test_non_string_traceparent_returns_none() -> None:
    assert parse_traceparent(None) is None
    assert parse_traceparent(42) is None
