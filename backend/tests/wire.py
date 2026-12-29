"""The examples of docs/EVENT_SCHEMA.md, so that tests and contract cannot drift apart."""

import json
import re
from pathlib import Path
from typing import Any

SCHEMA_DOC = Path(__file__).resolve().parents[2] / "docs" / "EVENT_SCHEMA.md"
EXAMPLES = [
    json.loads(block)
    for block in re.findall(r"```json\n(\{.*?)```", SCHEMA_DOC.read_text(), re.DOTALL)
    if '"..."' not in block
]
SPAN = next(e for e in EXAMPLES if e.get("event_type") == "span")
EVENT = next(e for e in EXAMPLES if e.get("event_type") == "event")
BATCH = next(e for e in EXAMPLES if "records" in e)
MISSING = object()


def with_value(record: dict[str, Any], path: str, value: object) -> dict[str, Any]:
    """A copy of ``record`` with the dotted ``path`` set, or removed for ``MISSING``."""
    copy: dict[str, Any] = json.loads(json.dumps(record))
    *parents, last = path.split(".")
    target = copy
    for parent in parents:
        target = target[parent]
    if value is MISSING:
        del target[last]
    else:
        target[last] = value
    return copy
