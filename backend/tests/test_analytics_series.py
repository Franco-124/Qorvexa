"""Time series of cost, latency and errors (API_CONTRACTS §8)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from tests.reader import Reader, call, reader

COSTS, LATENCY, ERRORS = (f"/api/v1/analytics/{name}" for name in ("costs", "latency", "errors"))
# Ten whole minutes, some time ago, so that the buckets do not depend on when the test runs.
START = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
PERIOD = {
    "from": START.isoformat(),
    "to": (START + timedelta(minutes=10)).isoformat(),
    "interval": "5m",
}


@pytest.fixture
def api(migrated_database_url: str) -> Iterator[Reader]:
    with reader(migrated_database_url) as value:
        yield value


def _at(minute: float, cost: str | None = None, **values: Any) -> dict[str, Any]:  # noqa: ANN401
    time = (START + timedelta(minutes=minute)).isoformat()
    return call(cost, **{"start_time": time, "end_time": time, "duration_ms": 0, **values})


def _time(minute: int) -> str:
    return (START + timedelta(minutes=minute)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def test_costs_fall_in_the_bucket_where_their_call_started(api: Reader) -> None:
    api.add(_at(0, "1"), _at(4.99, "2"), _at(4, None), _at(10, "9"), _at(-0.01, "9"))
    body = api.get(COSTS, **PERIOD)

    assert body["range"] == {"from": _time(0), "to": _time(10), "interval": "5m"}
    (group,) = body["groups"]
    assert group["group"] is None
    assert group["total"]["amount"] == "3.0000000000"
    assert group["series"] == [
        {"t": _time(0), "cost": "3.0000000000", "unavailable_count": 1},
        {"t": _time(5), "cost": "0.0000000000", "unavailable_count": 0},
    ]


def test_a_bucket_whose_calls_have_no_cost_is_unknown(api: Reader) -> None:
    api.add(_at(1, None))
    (group,) = api.get(COSTS, **PERIOD)["groups"]

    assert [point["cost"] for point in group["series"]] == [None, "0.0000000000"]


def test_costs_by_agent_keep_the_calls_without_one(api: Reader) -> None:
    api.add(_at(1, "1", agent_name="a"), _at(6, "5", agent_name="b"), _at(6, "3"))
    groups = api.get(COSTS, group_by="agent", **PERIOD)["groups"]

    assert [group["group"] for group in groups] == ["b", None, "a"]
    assert [point["cost"] for point in groups[2]["series"]] == ["1.0000000000", "0.0000000000"]


def test_only_the_most_expensive_groups_are_returned(api: Reader) -> None:
    api.add(*(_at(1, str(cost), model=f"m{cost}") for cost in range(1, 23)))
    body = api.get(COSTS, group_by="model", **PERIOD)

    assert [group["group"] for group in body["groups"]] == [f"m{n}" for n in range(22, 2, -1)]
    assert body["omitted_groups"] == 2


def test_latency_has_percentiles_only_where_there_are_calls(api: Reader) -> None:
    api.add(*(_at(1, duration_ms=ms) for ms in (100, 200, 300)))

    assert api.get(LATENCY, **PERIOD)["series"] == [
        {"t": _time(0), "requests": 3, "avg": 200.0, "p50": 200.0, "p95": 290.0, "p99": 298.0},
        {"t": _time(5), "requests": 0, "avg": None, "p50": None, "p95": None, "p99": None},
    ]


def test_errors_have_a_rate_and_their_types(api: Reader) -> None:
    api.add(_at(1), _at(1, failed=True), _at(6, failed=True), _at(6, failed=True))
    body = api.get(ERRORS, **PERIOD)

    assert [(point["errors"], point["error_rate"]) for point in body["series"]] == [
        (1, 0.5),
        (2, 1.0),
    ]
    assert body["top_errors"] == [{"error_type": "Timeout", "count": 3}]


def test_a_wrong_interval_or_group_is_refused(api: Reader) -> None:
    assert api.ask(COSTS, interval="7m").status_code == 400
    assert api.ask(COSTS, group_by="color").status_code == 400
    assert api.ask(LATENCY, interval="1m", **{"from": "2026-12-01T00:00:00Z"}).status_code == 422
