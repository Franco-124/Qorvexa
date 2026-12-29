"""Each example runs as a user runs it, and sends the trace that its README describes."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from fake_services import ANSWER, fake_services
from jsonschema import Draft202012Validator

EXAMPLES = Path(__file__).parents[1]
SCHEMA = EXAMPLES.parent / "docs" / "schemas" / "event-v1.schema.json"

OPENAI = "openai.chat.completions"
ANTHROPIC = "anthropic.messages"

# What each example prints, and its spans as (parent, name, kind, status, agent).
EXPECTED: dict[str, tuple[str, list[tuple[str | None, str, str, str, str | None]]]] = {
    "basic-openai": (
        f"{ANSWER}\n",
        [
            (None, "answer-question", "trace", "success", "support-agent"),
            ("answer-question", "find-order", "retrieval", "success", "support-agent"),
            ("answer-question", OPENAI, "llm", "success", "support-agent"),
        ],
    ),
    "anthropic": (
        f"{ANSWER}\n{ANSWER}\n",
        [
            (None, "handle-review", "trace", "success", None),
            ("handle-review", "classify", "custom", "success", None),
            ("classify", ANTHROPIC, "llm", "success", None),
            ("handle-review", "reply", "custom", "success", None),
            ("reply", ANTHROPIC, "llm", "success", None),
        ],
    ),
    "custom-agent": (
        "Take an umbrella: rain in Bogotá.\n",
        [
            (None, "plan-the-day", "trace", "success", "weather-agent"),
            ("plan-the-day", "weather-agent", "agent", "success", "weather-agent"),
            ("weather-agent", "ask-model", "llm", "success", "weather-agent"),
            ("weather-agent", "weather", "tool", "error", "weather-agent"),
            ("weather-agent", "weather", "tool", "success", "weather-agent"),
            ("weather-agent", "ask-model", "llm", "success", "weather-agent"),
        ],
    ),
    "multi-agent": (
        f"{ANSWER}\n",
        [
            (None, "debate", "trace", "success", None),
            ("debate", "optimist", "agent", "success", "optimist"),
            ("optimist", OPENAI, "llm", "success", "optimist"),
            ("debate", "skeptic", "agent", "success", "skeptic"),
            ("skeptic", OPENAI, "llm", "success", "skeptic"),
            ("debate", "judge", "agent", "success", "judge"),
            ("judge", OPENAI, "llm", "success", "judge"),
        ],
    ),
}


def _run(name: str) -> tuple[str, list[dict[str, Any]]]:
    """The output of an example and the records that it sent."""
    with fake_services() as services:
        environment = {
            **{key: value for key, value in os.environ.items() if "PROXY" not in key.upper()},
            "QORVEXA_API_KEY": "qvx_example",
            "QORVEXA_ENDPOINT": services.url,
            "OPENAI_API_KEY": "example",
            "OPENAI_BASE_URL": f"{services.url}/v1",
            "ANTHROPIC_API_KEY": "example",
            "ANTHROPIC_BASE_URL": services.url,
        }
        script = str(EXAMPLES / name / "main.py")
        done = subprocess.run(
            [sys.executable, script], env=environment, capture_output=True, text=True, timeout=60
        )
    assert (done.returncode, done.stderr) == (0, "")
    return done.stdout, services.records


def test_every_example_is_tested() -> None:
    assert {path.parent.name for path in EXAMPLES.glob("*/main.py")} == set(EXPECTED)


@pytest.mark.parametrize("name", EXPECTED)
def test_an_example_prints_its_answer_and_sends_its_trace(name: str) -> None:
    output, records = _run(name)

    expected_output, expected_spans = EXPECTED[name]
    assert output == expected_output
    spans = [record for record in records if record["event_type"] == "span"]
    names = {span["span_id"]: span["name"] for span in spans}
    sent = [
        (names.get(s["parent_span_id"]), s["name"], s["kind"], s["status"], s["agent_name"])
        for s in spans
    ]
    assert sorted(sent, key=str) == sorted(expected_spans, key=str)
    assert len({record["trace_id"] for record in records}) == 1
    for call in (span["llm"] for span in spans if span["kind"] == "llm"):
        assert call["usage"]["input_tokens"] > 0
        assert call["usage"]["output_tokens"] > 0


@pytest.mark.parametrize("name", EXPECTED)
def test_the_backend_accepts_what_an_example_sends(name: str) -> None:
    schema = json.loads(SCHEMA.read_text())
    _, records = _run(name)

    batch = {"schema_version": 1, "sdk": {"name": "s", "version": "1"}, "records": records}
    Draft202012Validator(schema).validate(batch)
