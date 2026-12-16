"""Wire format v1: span and event records and the batch envelope (EVENT_SCHEMA §1-3)."""

import json
import re
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType

import pytest

import qorvexa
from qorvexa.records import batch, event_record, span_record
from qorvexa.span import Content, LlmInfo, ReportedCost, SpanData, SpanError, Usage

EVENT_SCHEMA = Path(__file__).resolve().parents[3] / "docs" / "EVENT_SCHEMA.md"
RFC3339_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$")
START_NS = 1_765_800_001_000_000_000  # 2025-12-15T12:00:01Z
TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"


def _doc_example(heading: str) -> dict[str, object]:
    """The first JSON block after ``heading`` in EVENT_SCHEMA.md."""
    text = EVENT_SCHEMA.read_text(encoding="utf-8").split(heading, 1)[1]
    block = text.split("```json", 1)[1].split("```", 1)[0]
    loaded: dict[str, object] = json.loads(block)
    return loaded


def _span(**changes: object) -> SpanData:
    values: dict[str, object] = {
        "event_id": "0193c6f2-7a1b-7c3d-9e4f-0a1b2c3d4e5f",
        "trace_id": TRACE_ID,
        "span_id": "00f067aa0ba902b7",
        "parent_span_id": "a3ce929d0e0e4736",
        "kind": "llm",
        "name": "openai.chat.completions",
        "start_time_ns": START_NS,
        "duration_ns": 1_250_200_000,
        "status": "success",
        "error": None,
        "agent": "support-agent",
        "workflow": "customer-support",
        "llm": LlmInfo(
            "openai",
            "gpt-4.1-mini-2025-04-14",
            Usage(1000, 500, 200, None, 0),
            ReportedCost(Decimal("0.0012")),
        ),
        "metadata": MappingProxyType({"customer_tier": "gold"}),
        "content": None,
    }
    values.update(changes)
    return SpanData(**values)  # type: ignore[arg-type]


def test_span_record_has_the_fields_of_the_documented_example() -> None:
    example = _doc_example("## 2. Span record")
    example_llm = example["llm"]
    assert isinstance(example_llm, dict)

    record = span_record(_span(), environment="production")

    assert set(record) == set(example)
    llm = record["llm"]
    assert isinstance(llm, dict)
    assert set(llm) == set(example_llm)
    assert set(llm["usage"]) == set(example_llm["usage"]) - {"details"}
    json.dumps(record)  # JSON-serializable as is


def test_span_record_values_follow_the_field_rules() -> None:
    record = span_record(_span(), environment="production")

    assert record["event_type"] == "span"
    assert (record["kind"], record["status"], record["error"]) == ("llm", "success", None)
    assert (record["agent_name"], record["workflow_name"]) == ("support-agent", "customer-support")
    assert record["environment"] == "production"
    assert record["start_time"] == "2025-12-15T12:00:01.000000Z"
    assert record["end_time"] == "2025-12-15T12:00:02.250200Z"
    assert record["duration_ms"] == 1250.2
    assert record["metadata"] == {"customer_tier": "gold"}
    assert record["llm"] == {
        "provider": "openai",
        "model": "gpt-4.1-mini-2025-04-14",
        "usage": {
            "input_tokens": 1000,
            "output_tokens": 500,
            "cached_input_tokens": 200,
            "cache_write_input_tokens": None,
            "reasoning_tokens": 0,
        },
        "reported_cost": {"amount": "0.0012", "currency": "USD"},
    }


def test_end_time_is_never_before_start_time() -> None:
    record = span_record(_span(duration_ns=0), environment=None)

    for field in ("start_time", "end_time"):
        assert RFC3339_UTC.match(str(record[field]))
    start = datetime.fromisoformat(str(record["start_time"]).replace("Z", "+00:00"))
    end = datetime.fromisoformat(str(record["end_time"]).replace("Z", "+00:00"))
    assert end - start == timedelta(0)
    assert record["duration_ms"] == 0


def test_error_span_record_carries_type_and_message() -> None:
    record = span_record(
        _span(kind="tool", llm=None, status="error", error=SpanError("KeyError", "'x'")),
        environment=None,
    )

    assert record["status"] == "error"
    assert record["error"] == {"type": "KeyError", "message": "'x'"}
    assert record["llm"] is None
    assert record["environment"] is None


def test_unknown_usage_and_absent_cost_stay_null() -> None:
    record = span_record(_span(llm=LlmInfo("anthropic", "claude-sonnet-5-5")), environment=None)

    assert record["llm"] == {
        "provider": "anthropic",
        "model": "claude-sonnet-5-5",
        "usage": None,
        "reported_cost": None,
    }


def test_content_is_serialized_when_present() -> None:
    content = Content(input=[{"role": "user", "content": "hi"}], output="hello")

    record = span_record(_span(content=content), environment=None)

    assert record["content"] == {"input": [{"role": "user", "content": "hi"}], "output": "hello"}


def test_event_record_has_the_fields_of_the_documented_example() -> None:
    example = _doc_example("## 3. Event record")

    record = event_record(
        name="cache.miss",
        trace_id=TRACE_ID,
        span_id="a3ce929d0e0e4736",
        timestamp_ns=START_NS,
        attributes={"key_prefix": "faq"},
    )

    assert set(record) == set(example)
    assert record["event_type"] == "event"
    assert record["timestamp"] == "2025-12-15T12:00:01.000000Z"
    assert record["attributes"] == {"key_prefix": "faq"}
    assert record["event_id"] != example["event_id"]


def test_batch_envelope_matches_schema_version_and_sdk_identity() -> None:
    example = _doc_example("## 1. Envelope")
    record = span_record(_span(), environment=None)

    envelope = batch([record])

    assert set(envelope) == set(example)
    assert envelope["schema_version"] == 1
    assert envelope["sdk"] == {"name": "qorvexa-python", "version": qorvexa.__version__}
    assert envelope["records"] == [record]


@pytest.mark.parametrize("count", [0, 501])
def test_batch_rejects_record_counts_outside_1_to_500(count: int) -> None:
    with pytest.raises(ValueError, match="1-500"):
        batch([{}] * count)
