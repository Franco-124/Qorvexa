"""JSON Schema of the wire format, for SDKs in any language (EVENT_SCHEMA.md).

Usage: ``uv run python -m app.ingestion.wire_schema > ../docs/schemas/event-v1.schema.json``
"""

import json
import sys
from typing import Annotated, Any

from pydantic import ConfigDict, Field

from app.ingestion.records import MAX_RECORDS_PER_BATCH, Batch, Record

MAX_LINE = 100


class _DescribedBatch(Batch):
    """What an SDK sends. The backend checks more: dates, sizes and rules between fields."""

    model_config = ConfigDict(title="Qorvexa event batch v1")

    # ``Batch`` leaves the records unparsed, to reject them one by one.
    records: Annotated[  # type: ignore[assignment]
        list[Record], Field(min_length=1, max_length=MAX_RECORDS_PER_BATCH)
    ]


def wire_schema() -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **_DescribedBatch.model_json_schema(),
    }


def render() -> str:
    """The text of the published file."""
    return _format(wire_schema()) + "\n"


def _format(value: object, indent: str = "") -> str:
    """JSON with short values on one line, so that the file and its diffs stay readable."""
    line = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, dict | list) or len(indent) + len(line) <= MAX_LINE:
        return line
    inner = indent + "  "
    if isinstance(value, dict):
        items = [f"{json.dumps(key)}: {_format(item, inner)}" for key, item in value.items()]
    else:
        items = [_format(item, inner) for item in value]
    opening, closing = ("{", "}") if isinstance(value, dict) else ("[", "]")
    return f"{opening}\n{inner}" + f",\n{inner}".join(items) + f"\n{indent}{closing}"


if __name__ == "__main__":
    sys.stdout.write(render())
