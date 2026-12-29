"""Reliability of the whole platform (MASTER_SPEC §14.5, ARCHITECTURE §7.4).

Every test runs the real SDK against the real backend and PostgreSQL. It checks what the
application sees, and that the backend stores each record once or the SDK counts it as lost.
"""

import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from qorvexa import Client

from conftest import Platform, Project, wait_until
from link import State
from user_app import STEPS

SPANS = 50
RESULT = sum(range(SPANS))
STORED = {"job": 1, "step": SPANS}
BATCH = "/api/v1/events/batch"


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


def test_a_full_queue_drops_and_counts_records(platform: Platform, project: Project) -> None:
    platform.network.set(State.SILENT)
    with _client(platform, project, batch_size=5, max_queue_size=10) as client:
        assert _work(client) == RESULT

        platform.network.set(State.UP)

        assert client.flush(timeout=40)
        stats = client.stats()
    assert stats.dropped_queue_full > 0
    assert stats.sent + stats.dropped_queue_full == SPANS + 1
    assert sum(project.stored().values()) == stats.sent


def test_an_unknown_model_has_no_cost(platform: Platform, project: Project) -> None:
    record = {
        "event_type": "span",
        "event_id": "0193c6f2-7a1b-7c3d-9e4f-0a1b2c3d4e5f",
        "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
        "span_id": "00f067aa0ba902b7",
        "parent_span_id": None,
        "kind": "llm",
        "name": "call",
        "start_time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "end_time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "duration_ms": 1,
        "status": "success",
        "error": None,
        "llm": {
            "provider": "openai",
            "model": "not-a-model",
            "usage": {"input_tokens": 10, "output_tokens": 5},
        },
    }

    response = _post(platform, project, _envelope(record))

    assert response.json()["accepted"] == 1
    costs = "SELECT cost_source, cost_reason, cost_amount FROM spans WHERE project_id = $1"
    assert project.query(costs) == [("unavailable", "unknown_model", None)]


def _envelope(*records: object) -> bytes:
    sdk = {"name": "test", "version": "1"}
    return json.dumps({"schema_version": 1, "sdk": sdk, "records": records}).encode()


def _post(platform: Platform, project: Project, body: bytes) -> httpx.Response:
    headers = {"Authorization": f"Bearer {project.key}", "Content-Type": "application/json"}
    return httpx.post(platform.direct_url + BATCH, content=body, headers=headers)


@pytest.mark.parametrize(
    ("body", "status"),
    [
        (b"", 400),
        (b"\xff\xfe\x00", 400),
        (b'{"schema_version": 1, "records": [', 400),
        (b"[" * 100_000, 400),
        (b"null", 422),
        (b'{"schema_version": 2}', 422),
        (b" " * (1024 * 1024 + 1), 413),
        (_envelope(None, 1, "x", [], {}, {"event_type": "span"}), 202),
    ],
    ids=["empty", "binary", "cut", "deep", "null", "version", "large", "records"],
)
def test_malformed_requests_store_nothing_and_do_not_stop_the_backend(
    platform: Platform, project: Project, body: bytes, status: int
) -> None:
    response = _post(platform, project, body)

    assert response.status_code == status, response.text
    if status == 202:
        assert (response.json()["accepted"], len(response.json()["rejected"])) == (0, 6)
    with _client(platform, project) as client:
        assert _work(client) == RESULT
        _assert_stored_once(client, project)


def _run_app(platform: Platform, project: Project, *arguments: str) -> tuple[int, str, float]:
    environment = {
        **os.environ,
        "QORVEXA_API_KEY": project.key,
        "QORVEXA_ENDPOINT": platform.endpoint,
    }
    command = [sys.executable, str(Path(__file__).with_name("user_app.py")), *arguments]
    started = time.monotonic()
    done = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=30)
    return done.returncode, done.stdout, time.monotonic() - started


@pytest.mark.parametrize(("arguments", "code"), [((), 0), (("fail",), 3)])
def test_an_application_that_ends_delivers_what_is_queued(
    platform: Platform, project: Project, arguments: tuple[str, ...], code: int
) -> None:
    returned, output, _ = _run_app(platform, project, *arguments)

    assert (returned, output) == (code, f"{STEPS * (STEPS - 1)}\n")
    assert project.stored() == {"job": 1, "step": STEPS}


@pytest.mark.parametrize("state", [State.REFUSED, State.SILENT])
def test_an_application_ends_soon_without_a_backend(
    platform: Platform, project: Project, state: State
) -> None:
    platform.network.set(state)

    returned, output, seconds = _run_app(platform, project)

    assert (returned, output) == (0, f"{STEPS * (STEPS - 1)}\n")
    assert seconds < 10  # the SDK waits up to 5 s for the queue


def test_many_clients_at_once_store_everything(platform: Platform) -> None:
    projects = [platform.new_project() for _ in range(8)]

    def run(project: Project) -> None:
        with _client(platform, project) as client:
            _work(client)
            client.flush(timeout=40)

    threads = [threading.Thread(target=run, args=(project,)) for project in projects]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert [project.stored() for project in projects] == [STORED] * len(projects)
