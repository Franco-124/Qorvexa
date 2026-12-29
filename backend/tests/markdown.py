"""Reads the tables and JSON examples of the contract documents."""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

DOCS = Path(__file__).parents[2] / "docs"


def section(text: str, heading: str) -> str:
    """The text under ``heading``, until the next heading of the same or a higher level."""
    level = heading.index(" ")
    _, found, rest = f"\n{text}".partition(f"\n{heading}")
    assert found, f"no heading {heading!r}"
    return re.split(rf"\n#{{1,{level}}} ", rest, maxsplit=1)[0]


def table_rows(text: str) -> Iterator[list[str]]:
    """The cells of every table row, headers and separators included."""
    for line in text.splitlines():
        if line.startswith("|"):
            yield [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]]


def json_examples(text: str) -> list[Any]:
    return [json.loads(block) for block in re.findall(r"```json\n(\{.*?)```", text, re.DOTALL)]
