"""Analytics per model, and what every analytics endpoint shares (API_CONTRACTS §8)."""

from collections.abc import Iterator

import pytest

from tests.admin import admin_client
from tests.reader import Reader, call, reader, timed_span

MODELS = "/api/v1/analytics/models"
USAGE = {"input_tokens": 100, "output_tokens": 10, "cached_input_tokens": 40}


@pytest.fixture
def api(migrated_database_url: str) -> Iterator[Reader]:
    with reader(migrated_database_url) as value:
        yield value


def test_a_row_has_the_totals_of_the_calls_of_a_model(api: Reader) -> None:
    api.add(
        call("0.3", usage=USAGE, duration=100),
        call("0.1", usage=USAGE, duration=200),
        call("0.2", usage=USAGE, duration=300, failed=True),
        # Only LLM spans count, whatever their parent adds up to.
        timed_span(kind="agent", duration=9000),
    )

    assert api.get(MODELS)["data"] == [
        {
            "provider": "openai",
            "model": "gpt",
            "requests": 3,
            "cost": {
                "amount": "0.6000000000",
                "currency": "USD",
                "unavailable_count": 0,
                "estimated_count": 0,
                "complete": True,
            },
            "cost_per_execution": "0.2000000000",
            "tokens": {
                "input": 300,
                "output": 30,
                "cached_input": 120,
                "reasoning": None,
                "unknown_count": 0,
            },
            "latency_ms": {"avg": 200.0, "p50": 200.0, "p95": 290.0, "p99": 298.0},
            "error_rate": pytest.approx(1 / 3),
        }
    ]


def test_unknown_values_are_never_zero(api: Reader) -> None:
    api.add(call(None, model="dark"), call("0.5", model="mixed"), call(None, model="mixed"))
    mixed, dark = api.get(MODELS)["data"]

    assert (mixed["cost"]["amount"], mixed["cost"]["complete"]) == ("0.5000000000", False)
    assert mixed["cost"]["unavailable_count"] == 1
    assert dark["cost"]["amount"] is None
    assert dark["cost_per_execution"] is None
    assert dark["tokens"] == {
        "input": None,
        "output": None,
        "cached_input": None,
        "reasoning": None,
        "unknown_count": 1,
    }


def test_the_most_expensive_model_is_first(api: Reader) -> None:
    api.add(
        call(None, model="unknown"),
        call("0.1", model="cheap"),
        call("9", model="same", provider="b"),
        call("8", model="same", provider="a"),
    )
    rows = [(row["provider"], row["model"]) for row in api.get(MODELS)["data"]]

    assert rows == [("b", "same"), ("a", "same"), ("openai", "cheap"), ("openai", "unknown")]


def test_the_range_and_the_filters_choose_the_calls(api: Reader) -> None:
    api.add(
        call("1", model="old", age_minutes=60 * 30),
        call("1", model="planner", agent_name="planner"),
        call("1", model="failed", failed=True),
    )

    def names(**params: object) -> set[str]:
        return {row["model"] for row in api.get(MODELS, **params)["data"]}

    assert names() == {"planner", "failed"}
    assert names(agent="planner") == {"planner"}
    assert names(status="error") == {"failed"}
    assert names(model="nothing") == set()


def test_a_project_never_sees_the_calls_of_another(api: Reader, migrated_database_url: str) -> None:
    with reader(migrated_database_url) as other:
        other.add(call("1", model="private"))

    assert api.get(MODELS)["data"] == []


def test_analytics_need_a_session_and_a_project(api: Reader, migrated_database_url: str) -> None:
    with admin_client(migrated_database_url) as stranger:
        project = str(api.sender.project_id)
        assert stranger.get(MODELS, params={"project_id": project}).status_code == 401
    assert api.client.get(MODELS).status_code == 422
