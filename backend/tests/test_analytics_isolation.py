"""No analytics endpoint shows the data of another project."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest

from tests.reader import Reader, call, reader

ENDPOINTS = ["overview", "models", "agents", "workflows", "costs", "latency", "errors"]


@pytest.fixture
def api(migrated_database_url: str) -> Iterator[Reader]:
    with reader(migrated_database_url) as value:
        yield value


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_the_calls_of_another_project_change_nothing(
    endpoint: str, api: Reader, migrated_database_url: str
) -> None:
    now = datetime.now(UTC)
    period = {
        "from": (now - timedelta(hours=1)).isoformat(),
        "to": (now + timedelta(hours=1)).isoformat(),
    }
    failed_call = call("1", failed=True, agent_name="agent", workflow_name="workflow")
    empty = api.get(f"/api/v1/analytics/{endpoint}", **period)

    with reader(migrated_database_url) as other:
        other.add(failed_call)
        assert other.get(f"/api/v1/analytics/{endpoint}", **period) != empty

    assert api.get(f"/api/v1/analytics/{endpoint}", **period) == empty
