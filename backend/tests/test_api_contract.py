"""The OpenAPI document must match docs/API_CONTRACTS.md, in both directions."""

import re
from dataclasses import dataclass
from typing import Any

import pytest

from app.core.config import Settings
from app.main import create_app
from tests.markdown import DOCS, json_examples, section, table_rows

CONTRACT = (DOCS / "API_CONTRACTS.md").read_text(encoding="utf-8")

# Documented, not implemented yet. Remove each one when its endpoint is added.
PLANNED: set[tuple[str, str]] = set()

Operation = tuple[str, str]


@dataclass(frozen=True)
class Documented:
    """One row of an endpoint table: the third cell is the body, the query or the auth realm."""

    input: str
    success: str


def _documented() -> dict[Operation, Documented]:
    return {
        (cells[0].strip("`"), cells[1].strip("`")): Documented(
            cells[2] if len(cells) > 3 else "", cells[-1]
        )
        for cells in table_rows(CONTRACT)
        if re.fullmatch(r"`(GET|POST|PUT|PATCH|DELETE)`", cells[0])
    }


DOCUMENTED = _documented()
IMPLEMENTED = {key: row for key, row in DOCUMENTED.items() if key not in PLANNED}


@pytest.fixture
def openapi(settings: Settings) -> dict[str, Any]:
    return create_app(settings).openapi()


def _resolve(openapi: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """Follow ``$ref`` and take the non-null side of a nullable schema."""
    options = [item for item in schema.get("anyOf", []) if item.get("type") != "null"]
    if len(options) == 1:
        return _resolve(openapi, options[0])
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[1]
        return _resolve(openapi, openapi["components"]["schemas"][name])
    return schema


def _response(openapi: dict[str, Any], method: str, path: str) -> dict[str, Any]:
    responses = openapi["paths"][path][method.lower()]["responses"]
    success = next(value for status, value in responses.items() if status.startswith("2"))
    return _resolve(openapi, success["content"]["application/json"]["schema"])


def _assert_same_fields(
    openapi: dict[str, Any], schema: dict[str, Any], example: object, where: str
) -> None:
    schema = _resolve(openapi, schema)
    if isinstance(example, list):
        for item in example:
            _assert_same_fields(openapi, schema["items"], item, f"{where}[]")
    elif isinstance(example, dict) and "properties" in schema:
        assert set(example) == set(schema["properties"]), where
        for name, value in example.items():
            _assert_same_fields(openapi, schema["properties"][name], value, f"{where}.{name}")


def test_the_same_endpoints_are_documented_and_implemented(openapi: dict[str, Any]) -> None:
    implemented = {
        (method.upper(), path)
        for path, operations in openapi["paths"].items()
        for method in operations
    }

    assert set(DOCUMENTED) >= PLANNED
    assert implemented == set(IMPLEMENTED)


@pytest.mark.parametrize("operation", IMPLEMENTED, ids=" ".join)
def test_success_statuses_match(openapi: dict[str, Any], operation: Operation) -> None:
    method, path = operation
    documented = re.search(r"\b2\d\d\b", IMPLEMENTED[operation].success)
    responses = openapi["paths"][path][method.lower()]["responses"]

    assert documented is not None
    assert [status for status in responses if status.startswith("2")] == [documented[0]]


@pytest.mark.parametrize("operation", IMPLEMENTED, ids=" ".join)
def test_query_parameters_match(openapi: dict[str, Any], operation: Operation) -> None:
    method, path = operation
    row = IMPLEMENTED[operation]
    documented = set(re.findall(r"[?&](\w+)=", row.success))
    if row.input != "Admin" and method == "GET":
        documented |= set(re.findall(r"`(\w+)`", re.sub(r"\(.*\)", "", row.input)))
    if "common filters" in row.input:
        rules = section(CONTRACT, "### 1.4 Time and filters")
        filters = rules[rules.index("- Time-bounded") : rules.index("- Money")]
        documented |= set(re.findall(r"`(\w+)(?:=[^`]*)?`", filters)) - {"error", "success"}
    parameters = openapi["paths"][path][method.lower()].get("parameters", [])

    assert {item["name"] for item in parameters if item["in"] == "query"} == documented


@pytest.mark.parametrize(
    "operation",
    # Ingestion bodies are described by EVENT_SCHEMA.md, prices by the example of their section.
    [
        key
        for key in IMPLEMENTED
        if key[0] in {"POST", "PATCH"} and not key[1].startswith(("/api/v1/events", "/api/v1/pric"))
    ],
    ids=" ".join,
)
def test_body_fields_match(openapi: dict[str, Any], operation: Operation) -> None:
    method, path = operation
    cell = IMPLEMENTED[operation].input
    documented = {name: not optional for name, optional in re.findall(r'"(\w+)"(\?)?', cell)}
    documented |= dict.fromkeys(re.findall(r"`(\w+)`", cell), False)
    body = openapi["paths"][path][method.lower()].get("requestBody")
    schema = _resolve(openapi, body["content"]["application/json"]["schema"]) if body else {}
    required = schema.get("required", [])

    assert {name: name in required for name in schema.get("properties", {})} == documented


@pytest.mark.parametrize(
    ("heading", "operation"),
    [
        ("## 4. Projects", ("GET", "/api/v1/projects/{project_id}")),
        ("## 5. API keys", ("POST", "/api/v1/projects/{project_id}/keys")),
        ("## 6. Ingestion", ("POST", "/api/v1/events/batch")),
        ("## 9. Pricing", ("GET", "/api/v1/pricing/{provider}/{model}")),
    ],
)
def test_response_examples_match(
    openapi: dict[str, Any], heading: str, operation: Operation
) -> None:
    example = json_examples(section(CONTRACT, heading))[0]

    _assert_same_fields(openapi, _response(openapi, *operation), example, heading)


def test_analytics_examples_match(openapi: dict[str, Any]) -> None:
    overview, model, costs, latency, errors = json_examples(section(CONTRACT, "## 8. Analytics"))
    models = _response(openapi, "GET", "/api/v1/analytics/models")

    _assert_same_fields(openapi, models["properties"]["data"], [model], "ModelRow")
    common = {key: model[key] for key in model.keys() - {"provider", "model", "requests"}}
    for path, names in (
        ("agents", {"agent_name": "a", "executions": 1}),
        ("workflows", {"workflow_name": "w", "executions": 1, "agents": ["a"]}),
    ):
        rows = _response(openapi, "GET", f"/api/v1/analytics/{path}")["properties"]["data"]
        _assert_same_fields(openapi, rows, [common | names], path)
    overview["recent_traces"] = []  # described in §7
    overview_response = _response(openapi, "GET", "/api/v1/analytics/overview")
    _assert_same_fields(openapi, overview_response, overview, "overview")
    for path, example in (("costs", costs), ("latency", latency), ("errors", errors)):
        response = _response(openapi, "GET", f"/api/v1/analytics/{path}")
        _assert_same_fields(openapi, response, example, path)


def test_trace_examples_match(openapi: dict[str, Any]) -> None:
    summary, span = json_examples(section(CONTRACT, "## 7. Traces"))
    page = _response(openapi, "GET", "/api/v1/traces")
    detail = _response(openapi, "GET", "/api/v1/traces/{trace_id}")
    spans = _response(openapi, "GET", "/api/v1/traces/{trace_id}/spans")

    _assert_same_fields(openapi, page["properties"]["data"], [summary], "TraceSummary")
    _assert_same_fields(
        openapi, detail, summary | {"root_span_id": None, "metadata": {}}, "TraceDetail"
    )
    _assert_same_fields(openapi, spans["properties"]["data"], [span], "Span")
