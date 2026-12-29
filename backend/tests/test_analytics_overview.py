"""The overview (API_CONTRACTS §8)."""

from collections.abc import Iterator

import pytest

from tests.reader import Reader, call, reader, timed_span

OVERVIEW = "/api/v1/analytics/overview"
USAGE = {"input_tokens": 100, "output_tokens": 10}


@pytest.fixture
def api(migrated_database_url: str) -> Iterator[Reader]:
    with reader(migrated_database_url) as value:
        yield value


def test_the_overview_adds_up_the_calls_of_the_range(api: Reader) -> None:
    root = timed_span(name="support", agent_name="support")
    inside = {"trace_id": root["trace_id"], "parent_span_id": root["span_id"]}
    api.add(
        root,
        call("2", model="big", usage=USAGE, duration=100, **inside),
        call("1", model="small", usage=USAGE, duration=300, failed=True, **inside),
        call(None, model="local", provider="own", duration=200, **inside),
        call("9", age_minutes=60 * 30),
    )
    body = api.get(OVERVIEW)

    assert body["range"]["interval"] == "30m"
    assert body["totals"]["cost"]["amount"] == "3.0000000000"
    assert body["totals"]["cost"]["complete"] is False
    assert body["totals"]["tokens"]["input"] == 200
    assert body["totals"]["tokens"]["unknown_count"] == 1
    assert (body["totals"]["requests"], body["totals"]["traces"]) == (3, 1)
    assert body["totals"]["latency_ms"]["p50"] == 200.0
    assert body["totals"]["error_rate"] == pytest.approx(1 / 3)
    assert body["by_provider"] == [
        {"provider": "openai", "requests": 2, "cost": "3.0000000000"},
        {"provider": "own", "requests": 1, "cost": None},
    ]
    assert [row["model"] for row in body["by_model"]] == ["big", "small", "local"]
    assert [trace["name"] for trace in body["recent_traces"]] == ["support"]


def test_the_series_has_the_same_totals(api: Reader) -> None:
    api.add(call("2", usage=USAGE), call("1", usage=USAGE, failed=True, age_minutes=90))
    series = api.get(OVERVIEW)["series"]

    assert 48 <= len(series) <= 49
    assert sum(point["requests"] for point in series) == 2
    assert sum(point["errors"] for point in series) == 1
    assert sum(point["tokens"] for point in series) == 220
    assert sum(float(point["cost"]) for point in series) == 3


def test_a_call_without_usage_has_unknown_tokens(api: Reader) -> None:
    api.add(call(None))
    point = next(point for point in api.get(OVERVIEW)["series"] if point["requests"])

    assert point["cost"] is point["tokens"] is None


def test_an_empty_project_has_zeros_and_no_rates(api: Reader) -> None:
    body = api.get(OVERVIEW)

    assert body["totals"]["cost"]["amount"] == "0.0000000000"
    assert body["totals"]["tokens"]["input"] == body["totals"]["requests"] == 0
    assert body["totals"]["error_rate"] is body["totals"]["latency_ms"]["p95"] is None
    assert body["by_model"] == body["recent_traces"] == []


def test_only_ten_recent_traces_are_returned(api: Reader) -> None:
    api.add(*(timed_span(name=f"t{n}", age_minutes=n + 1) for n in range(12)))
    body = api.get(OVERVIEW)

    assert [trace["name"] for trace in body["recent_traces"]] == [f"t{n}" for n in range(10)]
    assert body["totals"]["traces"] == 12


def test_filters_apply_to_every_part(api: Reader) -> None:
    api.add(call("1", agent_name="a", name="a"), call("2", agent_name="b", name="b"))
    body = api.get(OVERVIEW, agent="a")

    assert body["totals"]["cost"]["amount"] == "1.0000000000"
    assert (body["totals"]["traces"], len(body["recent_traces"])) == (1, 1)
    assert sum(point["requests"] for point in body["series"]) == 1
