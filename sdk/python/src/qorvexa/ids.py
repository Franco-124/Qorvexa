"""Identifier generation and W3C ``traceparent`` handling (ADR 0003).

* ``trace_id``: 32 lowercase hex chars (128-bit), never all zeros.
* ``span_id``: 16 lowercase hex chars (64-bit), never all zeros.
* ``event_id``: UUIDv7 string (RFC 9562), time-ordered; the idempotency key of a record.

IDs come from the OS random source (``secrets``) rather than the ``random`` module: user code may
seed ``random`` and forked processes share its state, either of which would collide IDs.
"""

from __future__ import annotations

import re
import secrets
import time
from dataclasses import dataclass

_TRACE_ID = re.compile(r"[0-9a-f]{32}")
_SPAN_ID = re.compile(r"[0-9a-f]{16}")
_TRACEPARENT = re.compile(
    r"(?P<version>[0-9a-f]{2})-(?P<trace_id>[0-9a-f]{32})-(?P<span_id>[0-9a-f]{16})"
    r"-(?P<flags>[0-9a-f]{2})(?P<rest>-.*)?"
)
_SAMPLED_FLAG = 0x01
_UUID_VERSION_7 = 0x7 << 76
_UUID_VARIANT_RFC = 0b10 << 62
_LOW_62_BITS = (1 << 62) - 1


@dataclass(frozen=True)
class TraceParent:
    """A parsed W3C ``traceparent``: the remote caller's trace and span."""

    trace_id: str
    span_id: str
    sampled: bool = True


def new_trace_id() -> str:
    """Return a random, non-zero 128-bit trace ID as 32 lowercase hex chars."""
    return _random_hex(128)


def new_span_id() -> str:
    """Return a random, non-zero 64-bit span ID as 16 lowercase hex chars."""
    return _random_hex(64)


def new_event_id() -> str:
    """Return a UUIDv7 string: 48-bit Unix milliseconds followed by 74 random bits."""
    unix_ms = time.time_ns() // 1_000_000
    random = secrets.randbits(74)  # one read of the OS source: it is most of the cost of a span
    value = (
        (unix_ms & 0xFFFF_FFFF_FFFF) << 80
        | _UUID_VERSION_7
        | (random >> 62) << 64
        | _UUID_VARIANT_RFC
        | random & _LOW_62_BITS
    )
    text = f"{value:032x}"
    return f"{text[:8]}-{text[8:12]}-{text[12:16]}-{text[16:20]}-{text[20:]}"


def is_valid_trace_id(value: str) -> bool:
    """Whether ``value`` is 32 lowercase hex chars and not all zeros."""
    return _TRACE_ID.fullmatch(value) is not None and value.strip("0") != ""


def is_valid_span_id(value: str) -> bool:
    """Whether ``value`` is 16 lowercase hex chars and not all zeros."""
    return _SPAN_ID.fullmatch(value) is not None and value.strip("0") != ""


def format_traceparent(trace_id: str, span_id: str, sampled: bool = True) -> str:
    """Build a version ``00`` ``traceparent`` header value."""
    flags = _SAMPLED_FLAG if sampled else 0
    return f"00-{trace_id}-{span_id}-{flags:02x}"


def parse_traceparent(value: object) -> TraceParent | None:
    """Parse a ``traceparent`` value; return ``None`` when it is invalid. Never raises.

    Follows W3C Trace Context: version ``ff`` and all-zero IDs are invalid, version ``00`` has
    exactly four fields, and later versions may append ``-``-separated fields.
    """
    if not isinstance(value, str):
        return None
    match = _TRACEPARENT.fullmatch(value.strip())
    if match is None:
        return None
    version, trace_id, span_id = match["version"], match["trace_id"], match["span_id"]
    if version == "ff" or (version == "00" and match["rest"] is not None):
        return None
    if not (is_valid_trace_id(trace_id) and is_valid_span_id(span_id)):
        return None
    return TraceParent(trace_id, span_id, sampled=bool(int(match["flags"], 16) & _SAMPLED_FLAG))


def _random_hex(bits: int) -> str:
    while True:
        value = secrets.randbits(bits)
        if value:
            return f"{value:0{bits // 4}x}"
