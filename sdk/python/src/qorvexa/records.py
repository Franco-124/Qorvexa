"""Wire format v1: JSON-ready span and event records and the batch envelope.

The contract lives in ``docs/EVENT_SCHEMA.md``. Records are plain ``dict`` objects built once,
when a span ends or an event is captured, so the transport (P1-6) only queues and sends them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import version

from qorvexa.ids import new_event_id
from qorvexa.span import LlmInfo, MetadataValue, SpanData

Record = dict[str, object]

SCHEMA_VERSION = 1
SDK_NAME = "qorvexa-python"
SDK_VERSION: str = version("qorvexa")
MAX_RECORDS_PER_BATCH = 500
_NS_PER_SECOND = 1_000_000_000
_NS_PER_MS = 1_000_000


def span_record(data: SpanData, *, environment: str | None) -> Record:
    """Serialize a finished span (EVENT_SCHEMA §2). ``end_time`` uses the monotonic duration."""
    return {
        "event_type": "span",
        "event_id": data.event_id,
        "trace_id": data.trace_id,
        "span_id": data.span_id,
        "parent_span_id": data.parent_span_id,
        "kind": data.kind,
        "name": data.name,
        "start_time": format_timestamp(data.start_time_ns),
        "end_time": format_timestamp(data.start_time_ns + data.duration_ns),
        "duration_ms": round(data.duration_ns / _NS_PER_MS, 3),
        "status": data.status,
        "error": None if data.error is None else asdict(data.error),
        "agent_name": data.agent,
        "workflow_name": data.workflow,
        "environment": environment,
        "llm": None if data.llm is None else _llm(data.llm),
        "metadata": dict(data.metadata),
        "content": None if data.content is None else asdict(data.content),
    }


def event_record(
    *,
    name: str,
    trace_id: str,
    span_id: str | None,
    timestamp_ns: int,
    attributes: Mapping[str, MetadataValue],
) -> Record:
    """Serialize a point-in-time event captured inside a trace (EVENT_SCHEMA §3)."""
    return {
        "event_type": "event",
        "event_id": new_event_id(),
        "trace_id": trace_id,
        "span_id": span_id,
        "name": name,
        "timestamp": format_timestamp(timestamp_ns),
        "attributes": dict(attributes),
    }


def batch(records: Sequence[Record]) -> Record:
    """Wrap 1-500 records in the request envelope (EVENT_SCHEMA §1)."""
    if not 1 <= len(records) <= MAX_RECORDS_PER_BATCH:
        raise ValueError(f"a batch holds 1-{MAX_RECORDS_PER_BATCH} records, got {len(records)}")
    return {
        "schema_version": SCHEMA_VERSION,
        "sdk": {"name": SDK_NAME, "version": SDK_VERSION},
        "records": list(records),
    }


def format_timestamp(unix_ns: int) -> str:
    """RFC 3339 UTC with microsecond precision, e.g. ``2026-12-15T12:00:01.000000Z``."""
    seconds, remainder_ns = divmod(unix_ns, _NS_PER_SECOND)
    moment = datetime.fromtimestamp(seconds, tz=timezone.utc)
    # Not strftime: this runs twice for each span, and isoformat is several times faster.
    return f"{moment.isoformat()[:19]}.{remainder_ns // 1000:06d}Z"


def _llm(llm: LlmInfo) -> Record:
    cost = llm.reported_cost
    return {
        "provider": llm.provider,
        "model": llm.model,
        "usage": None if llm.usage is None else asdict(llm.usage),
        "reported_cost": None
        if cost is None
        else {"amount": str(cost.amount), "currency": cost.currency},
    }
