"""Traces read API (API_CONTRACTS §7)."""

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.admin import admin_client, create_admin, log_in
from tests.ingestion import Sender, sender, span

TRACES = "/api/v1/traces"
NOW = datetime.now(UTC)


@dataclass(frozen=True)
class Reader:
    client: TestClient
    sender: Sender

    def get(self, path: str = TRACES, /, **params: object) -> Any:  # noqa: ANN401
        query = {"project_id": str(self.sender.project_id), **params}
        response = self.client.get(path, params=query)  # type: ignore[arg-type]
        assert response.status_code == 200, response.text
        return response.json()

    def names(self, **params: object) -> list[str]:
        return [trace["name"] for trace in self.get(TRACES, **params)["data"]]

    def add(self, *records: dict[str, Any]) -> None:
        response = self.sender.send(*records)
        assert response.json()["accepted"] == len(records), response.text


@pytest.fixture
def reader(migrated_database_url: str) -> Iterator[Reader]:
    with sender(migrated_database_url) as source, admin_client(migrated_database_url) as client:
        log_in(client, create_admin(migrated_database_url))
        yield Reader(client, source)


def _root(name: str, age_minutes: float = 1, duration: float = 0, **values: Any) -> dict[str, Any]:  # noqa: ANN401
    start = NOW - timedelta(minutes=age_minutes)
    end = start + timedelta(milliseconds=duration)
    times = {"start_time": start.isoformat(), "end_time": end.isoformat(), "duration_ms": duration}
    return span(name=name, **times, **values)


def _call(parent: dict[str, Any], cost: str | None, **llm: Any) -> dict[str, Any]:  # noqa: ANN401
    usage = {"input_tokens": 10, "output_tokens": 5, "cached_input_tokens": 4}
    reported = None if cost is None else {"amount": cost, "currency": "USD"}
    call = {"provider": "openai", "model": "gpt", "usage": usage, "reported_cost": reported}
    ids = {"trace_id": parent["trace_id"], "parent_span_id": parent["span_id"]}
    return span(kind="llm", name="call", llm={**call, **llm}, **ids)


def test_a_summary_has_the_totals_of_the_trace(reader: Reader) -> None:
    root = _root(
        "support",
        duration=1500,
        agent_name="agent",
        workflow_name="flow",
        environment="prod",
        metadata={"tier": "gold"},
    )
    reader.add(root, _call(root, "0.25"), _call(root, None, provider="anthropic"))

    page = reader.get()

    start = datetime.fromisoformat(root["start_time"]).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    summary = {
        "trace_id": root["trace_id"],
        "name": "support",
        "status": "success",
        "agent_name": "agent",
        "workflow_name": "flow",
        "environment": "prod",
        "start_time": start,
        "duration_ms": 1500,
        "span_count": 3,
        "llm_call_count": 2,
        "error_count": 0,
        "providers": ["anthropic", "openai"],
        "tokens": {
            "input": 20,
            "output": 10,
            "cached_input": 8,
            "reasoning": 0,
            "unknown_count": 0,
        },
        "cost": {
            "amount": "0.2500000000",
            "currency": "USD",
            "unavailable_count": 1,
            "estimated_count": 0,
            "complete": False,
        },
    }
    assert page == {"data": [summary], "next_cursor": None, "has_more": False}
    detail = reader.get(f"{TRACES}/{root['trace_id']}")
    assert detail == {**summary, "root_span_id": root["span_id"], "metadata": {"tier": "gold"}}


def test_unknown_totals_are_null_and_never_zero(reader: Reader) -> None:
    unknown, free = _root("unknown"), _root("no-calls", 2)
    call = _call(unknown, None, usage=None)
    reader.add(unknown, call, free)

    first, second = reader.get()["data"]

    assert first["cost"]["amount"] is None
    assert (first["tokens"]["input"], first["tokens"]["output"]) == (None, None)
    assert first["tokens"]["unknown_count"] == 1
    assert (second["cost"]["amount"], second["cost"]["complete"]) == ("0.0000000000", True)
    assert second["tokens"]["input"] == 0


def test_pages_cover_every_trace_once_in_order(reader: Reader) -> None:
    shared = [_root(f"t{i}", age_minutes=5, duration=i % 3) for i in range(7)]  # same start time
    reader.add(*shared, _root("t7", 1, 9), _root("t8", 9, 1))
    calls = [_call(root, f"0.{i % 3}") for i, root in enumerate(shared)]
    reader.add(*calls)
    fields: dict[str, Callable[[dict[str, Any]], Any]] = {
        "-start_time": lambda trace: trace["start_time"],
        "start_time": lambda trace: trace["start_time"],
        "-duration": lambda trace: trace["duration_ms"],
        "-cost": lambda trace: trace["cost"]["amount"],
    }

    for sort, field in fields.items():
        seen, cursor, pages = [], None, 0
        while pages == 0 or cursor:
            page = reader.get(TRACES, sort=sort, limit=2, **({"cursor": cursor} if cursor else {}))
            assert page["has_more"] is (page["next_cursor"] is not None)
            seen += page["data"]
            cursor, pages = page["next_cursor"], pages + 1
        assert pages == 5
        assert len({trace["trace_id"] for trace in seen}) == 9
        values = [field(trace) for trace in seen]
        assert values == sorted(values, reverse=sort.startswith("-"))


def test_a_new_trace_does_not_shift_the_next_page(reader: Reader) -> None:
    reader.add(_root("a", 3), _root("b", 2))
    cursor = reader.get(limit=1)["next_cursor"]

    reader.add(_root("new", 1))

    assert reader.names(limit=1, cursor=cursor) == ["a"]


def test_filters_narrow_the_list(reader: Reader) -> None:
    gold = _root("gold", 1, agent_name="a1", environment="prod", metadata={"tier": "gold", "n": 1})
    error = {"type": "E", "message": None}
    failed = _root("failed", 2, workflow_name="w1", status="error", error=error)
    child = _call(failed, None, provider="anthropic", model="claude")
    reader.add(gold, _call(gold, None), failed, {**child, "metadata": {"step": "x"}})

    def names(**params: str) -> list[str]:
        return reader.names(**params)

    assert names() == ["gold", "failed"]
    assert names(agent="a1") == names(environment="prod") == names(status="success") == ["gold"]
    assert names(workflow="w1") == names(status="error") == names(model="claude") == ["failed"]
    assert names(provider="openai") == ["gold"]
    assert names(provider="openai", model="claude") == []  # both on the same call
    assert names(**{"metadata.tier": "gold", "provider": "openai"}) == ["gold"]
    assert names(**{"metadata.step": "x"}) == ["failed"]
    assert names(**{"metadata.n": "1"}) == []  # a number, not the string "1"


def test_the_time_range_selects_by_start_time(reader: Reader) -> None:
    reader.add(_root("recent", 5), _root("old", 60 * 48))
    old = NOW - timedelta(hours=48)

    assert reader.names() == ["recent"]
    assert reader.names(**{"from": (old - timedelta(hours=1)).isoformat()}) == ["recent", "old"]
    assert reader.names(**{"from": old.isoformat(), "to": NOW.isoformat()}) == ["recent", "old"]
    assert reader.names(to=old.isoformat()) == []  # the end is exclusive


@pytest.mark.parametrize("path", [TRACES, f"{TRACES}/{{id}}", f"{TRACES}/{{id}}/spans"])
def test_every_endpoint_is_isolated_by_project(reader: Reader, path: str) -> None:
    root = _root("private")
    reader.add(root)
    url = path.format(id=root["trace_id"])
    other = reader.client.post("/api/v1/projects", json={"name": uuid.uuid4().hex}).json()["id"]

    def get(project_id: str | None) -> Any:  # noqa: ANN401
        return reader.client.get(url, params={"project_id": project_id} if project_id else {})

    foreign = get(other)
    assert foreign.status_code == 404 or foreign.json()["data"] == []
    assert get(str(uuid.uuid4())).status_code == 404
    assert get(None).status_code == 422
    reader.client.cookies.clear()
    assert get(str(reader.sender.project_id)).status_code == 401
    assert reader.sender.client.get(url, params={"project_id": other}).status_code == 401


@pytest.mark.parametrize(
    ("params", "status"),
    [
        ({"sort": "name"}, 400),
        ({"cursor": "nope"}, 400),
        ({"limit": 0}, 422),
        ({"limit": 201}, 422),
        ({"status": "incomplete"}, 400),
    ],
)
def test_invalid_parameters(reader: Reader, params: dict[str, object], status: int) -> None:
    query = {"project_id": str(reader.sender.project_id), **params}

    assert reader.client.get(TRACES, params=query).status_code == status  # type: ignore[arg-type]


@pytest.mark.parametrize("trace_id", ["0" * 31, "Z" * 32, "%00" * 32, "f" * 32])
def test_an_unknown_trace_is_not_found(reader: Reader, trace_id: str) -> None:
    params = {"project_id": str(reader.sender.project_id)}

    for path in (f"{TRACES}/{trace_id}", f"{TRACES}/{trace_id}/spans"):
        assert reader.client.get(path, params=params).status_code == 404


def test_spans_come_in_order_with_their_events(reader: Reader) -> None:
    root = _root("support", 5, status="error", error={"type": "E", "message": "boom"})
    call = {**_call(root, "0.25"), "metadata": {"tier": "gold"}}
    orphan = {**_call(root, None, usage=None), "parent_span_id": "a" * 16, "kind": "tool"}
    del orphan["llm"]
    event = {
        "event_type": "event",
        "event_id": str(uuid.uuid4()),
        "trace_id": root["trace_id"],
        "span_id": root["span_id"],
        "name": "cache.miss",
        "timestamp": root["start_time"],
        "attributes": {"k": 1},
    }
    reader.add(event, call, orphan, root)

    body = reader.get(f"{TRACES}/{root['trace_id']}/spans")

    spans = {item["span_id"]: item for item in body["data"]}
    assert body["data"][0]["span_id"] == root["span_id"]
    assert spans[root["span_id"]]["error"] == {"type": "E", "message": "boom"}
    assert (spans[root["span_id"]]["usage"], spans[root["span_id"]]["cost"]) == (None, None)
    assert spans[call["span_id"]]["usage"] == {
        "input_tokens": 10,
        "output_tokens": 5,
        "cached_input_tokens": 4,
        "cache_write_input_tokens": None,
        "reasoning_tokens": None,
    }
    assert spans[call["span_id"]]["cost"] == {
        "amount": "0.2500000000",
        "currency": "USD",
        "source": "provider_reported",
        "reason": None,
        "pricing_record_id": None,
    }
    assert spans[call["span_id"]]["metadata"] == {"tier": "gold"}
    assert {key: item["orphan"] for key, item in spans.items()} == {
        root["span_id"]: False,
        call["span_id"]: False,
        orphan["span_id"]: True,
    }
    assert [(item["name"], item["attributes"]) for item in body["events"]] == [
        ("cache.miss", {"k": 1})
    ]
