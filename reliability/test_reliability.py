"""Reliability of the whole platform (MASTER_SPEC §14.5, ARCHITECTURE §7.4).

Every test runs the real SDK against the real backend and PostgreSQL. It checks what the
application sees, and that the backend stores each record once or the SDK counts it as lost.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from qorvexa import Client

from conftest import Platform, Project, wait_until
from link import State

SPANS = 50
RESULT = sum(range(SPANS))
STORED = {"job": 1, "step": SPANS}


@contextmanager
def _client(platform: Platform, project: Project, **settings: float) -> Iterator[Client]:
    options = {"timeout": 1.0, "max_retries": 12, "batch_size": 20, **settings}
    client = Client(api_key=project.key, endpoint=platform.endpoint, **options)  # type: ignore[arg-type]
    try:
        yield client
    finally:
        client.close(timeout=0.5)


def _work(client: Client) -> int:
    """The application: a result that does not depend on the telemetry, and quickly."""

    @client.span("step", "tool")
    def step(number: int) -> int:
        return number

    started = time.perf_counter()
    with client.trace("job"):
        result = sum(step(number) for number in range(SPANS))
    assert time.perf_counter() - started < 0.5
    return result


def _assert_stored_once(client: Client, project: Project) -> None:
    assert client.flush(timeout=40)
    assert client.stats().sent == SPANS + 1
    assert project.stored() == STORED
    totals = "SELECT span_count, status FROM traces WHERE project_id = $1"
    assert project.query(totals) == [(SPANS + 1, "success")]


@pytest.mark.parametrize("state", [State.REFUSED, State.SILENT])
def test_records_wait_for_a_backend_that_comes_back(
    platform: Platform, project: Project, state: State
) -> None:
    platform.network.set(state)
    with _client(platform, project) as client:
        assert _work(client) == RESULT
        assert not client.flush(timeout=1.5)
        assert project.stored() == {}

        platform.network.set(State.UP)

        _assert_stored_once(client, project)


@pytest.mark.parametrize("state", [State.REFUSED, State.SILENT])
def test_records_wait_for_a_database_that_comes_back(
    platform: Platform, project: Project, state: State
) -> None:
    platform.database.set(state)
    with _client(platform, project) as client:
        assert _work(client) == RESULT
        assert not client.flush(timeout=1.5)
        assert platform.is_alive()
        assert not platform.is_ready()

        platform.database.set(State.UP)

        _assert_stored_once(client, project)


def test_a_batch_whose_answer_is_lost_is_not_stored_twice(
    platform: Platform, project: Project
) -> None:
    platform.network.set(State.ANSWERS_LOST)
    with _client(platform, project) as client:
        assert _work(client) == RESULT
        wait_until(lambda: sum(project.stored().values()) > 0)

        platform.network.set(State.UP)

        _assert_stored_once(client, project)


def test_a_restart_of_the_backend_loses_nothing(platform: Platform, project: Project) -> None:
    with _client(platform, project, batch_size=1) as client:
        assert _work(client) == RESULT
        wait_until(lambda: sum(project.stored().values()) > 0)

        platform.stop_server()
        platform.start_server()

        _assert_stored_once(client, project)
