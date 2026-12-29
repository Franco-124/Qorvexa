"""Analytics per agent and workflow (API_CONTRACTS §8, ADR 0012)."""

from collections.abc import Iterator
from typing import Any

import pytest

from tests.reader import Reader, call, reader, timed_span

AGENTS = "/api/v1/analytics/agents"
WORKFLOWS = "/api/v1/analytics/workflows"


@pytest.fixture
def api(migrated_database_url: str) -> Iterator[Reader]:
    with reader(migrated_database_url) as value:
        yield value


def _under(parent: dict[str, Any], **values: object) -> dict[str, Any]:
    names = {key: parent.get(key) for key in ("agent_name", "workflow_name")}
    ids = {"trace_id": parent["trace_id"], "parent_span_id": parent["span_id"]}
    return {**names, **ids, **values}


def _executions(api: Reader, path: str = AGENTS, **params: object) -> dict[str, int]:
    name = "agent_name" if path == AGENTS else "workflow_name"
    return {row[name]: row["executions"] for row in api.get(path, **params)["data"]}


def test_a_trace_with_an_agent_is_one_execution_whatever_it_contains(api: Reader) -> None:
    root = timed_span(duration=400, agent_name="support")
    step = timed_span(kind="agent", duration=50, **_under(root))
    api.add(root, step, call("0.2", duration=30, **_under(step)), call("0.1", **_under(root)))
    failure = {"type": "Timeout", "message": None}
    api.add(timed_span(duration=200, agent_name="support", status="error", error=failure))
    row = api.get(AGENTS)["data"][0]

    assert row["executions"] == 2
    assert row["cost"]["amount"] == "0.3000000000"
    assert row["cost_per_execution"] == "0.1500000000"
    assert row["latency_ms"]["avg"] == 300.0
    assert row["error_rate"] == 0.5


def test_each_agent_of_a_trace_has_its_own_executions(api: Reader) -> None:
    root = timed_span(agent_name="lead", workflow_name="flow")
    writers = [timed_span(**_under(root, agent_name="writer")) for _ in range(2)]
    api.add(root, *writers, call("1", **_under(writers[0])))

    assert _executions(api) == {"writer": 2, "lead": 1}
    assert _executions(api, WORKFLOWS) == {"flow": 1}
    assert api.get(WORKFLOWS)["data"][0]["agents"] == ["lead", "writer"]


def test_a_late_parent_corrects_the_executions(api: Reader) -> None:
    root = timed_span(agent_name="support")
    api.add(*(timed_span(**_under(root)) for _ in range(3)))
    assert _executions(api) == {"support": 3}

    api.add(root)
    assert _executions(api) == {"support": 1}


def test_an_agent_without_calls_costs_nothing_and_unknown_costs_stay_unknown(api: Reader) -> None:
    api.add(timed_span(agent_name="idle"))
    unpriced = timed_span(agent_name="unpriced")
    api.add(unpriced, call(None, **_under(unpriced)))
    rows = {row["agent_name"]: row for row in api.get(AGENTS)["data"]}

    assert rows["idle"]["cost"]["amount"] == rows["idle"]["cost_per_execution"] == "0.0000000000"
    assert rows["unpriced"]["cost"]["amount"] is rows["unpriced"]["cost_per_execution"] is None


def test_a_model_filter_keeps_the_executions_of_the_agents_that_called_it(api: Reader) -> None:
    root = timed_span(agent_name="support")
    api.add(root, call("1", model="a", **_under(root)), call("2", model="b", **_under(root)))
    api.add(timed_span(agent_name="idle"))
    row = api.get(AGENTS, model="a")["data"][0]

    assert (row["cost"]["amount"], row["executions"]) == ("1.0000000000", 1)
    assert _executions(api, model="a") == {"support": 1}
    assert _executions(api, agent="idle") == {"idle": 1}


def test_names_of_other_projects_are_not_shown(api: Reader, migrated_database_url: str) -> None:
    with reader(migrated_database_url) as other:
        other.add(timed_span(agent_name="private", workflow_name="private"))

    assert _executions(api) == _executions(api, WORKFLOWS) == {}
