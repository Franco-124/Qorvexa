"""docs/schemas/event-v1.schema.json, the models and docs/EVENT_SCHEMA.md say the same."""

import json
import re
from datetime import UTC, datetime
from typing import Any

import pytest

from app.ingestion.validation import parse_batch
from app.ingestion.wire_schema import render
from tests.markdown import DOCS, json_examples, section, table_rows

DOCUMENT = (DOCS / "EVENT_SCHEMA.md").read_text(encoding="utf-8")
SCHEMA_FILE = DOCS / "schemas" / "event-v1.schema.json"
DEFINITIONS: dict[str, Any] = json.loads(render())["$defs"]


def _fields(heading: str) -> dict[str, str]:
    """Field name to the cell that follows it, for the tables under ``heading``."""
    return {
        name: cells[1] if len(cells) < 4 else cells[2]
        for cells in table_rows(section(DOCUMENT, heading))
        for name in re.findall(r"`(\w+)`", cells[0])
    }


def test_the_published_schema_is_up_to_date() -> None:
    assert SCHEMA_FILE.read_text(encoding="utf-8") == render(), (
        "Run: uv run python -m app.ingestion.wire_schema > ../docs/schemas/event-v1.schema.json"
    )


@pytest.mark.parametrize(
    ("heading", "definition"), [("### 2.1", "SpanRecord"), ("## 3. Event", "EventRecord")]
)
def test_record_fields_match_the_document(heading: str, definition: str) -> None:
    schema = DEFINITIONS[definition]
    documented = _fields(heading)

    assert set(schema["properties"]) == set(documented)
    assert set(schema["required"]) == {name for name, need in documented.items() if need == "yes"}


def test_llm_and_usage_fields_match_the_document() -> None:
    documented = _fields("### 2.2")
    llm, usage = DEFINITIONS["Llm"], DEFINITIONS["Usage"]

    assert set(llm["properties"]) | set(usage["properties"]) == set(documented)
    assert set(llm["required"]) == {name for name, need in documented.items() if need == "yes"}


def test_limits_are_in_the_schema() -> None:
    span = DEFINITIONS["SpanRecord"]["properties"]

    assert json.loads(render())["properties"]["records"]["maxItems"] == 500
    assert span["trace_id"]["pattern"] == "^(?!0+$)[0-9a-f]{32}$"
    assert span["metadata"]["maxProperties"] == 64
    assert DEFINITIONS["ReportedCost"]["properties"]["amount"]["type"] == "string"


def test_the_documented_batch_is_accepted() -> None:
    (batch,) = json_examples(section(DOCUMENT, "## 6. Complete minimal batch"))

    parsed = parse_batch(json.dumps(batch).encode(), datetime(2026, 12, 15, 12, 1, tzinfo=UTC))

    assert len(parsed.records) == 2
    assert not parsed.rejected
