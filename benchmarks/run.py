"""Measure an installation against the targets of docs/ARCHITECTURE.md §8.

`docker/test-compose.sh` starts it. The database and the backend share two CPUs, as on a small host.
"""

import os
import secrets
import statistics
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

DASHBOARD = os.environ["QORVEXA_E2E_DASHBOARD"]
API = os.environ["QORVEXA_E2E_API"]
CPUS = "0,1"
SENDERS, BATCH, SECONDS = 4, 100, 30
MIN_SPANS_PER_SECOND = 1_000
REPEATS, MAX_P95_MS = 30, 1_000
SECTIONS = ["overview", "models", "agents", "workflows", "costs", "latency", "errors"]


def _compose(*command: str, stdin: str = "") -> str:
    return subprocess.run(
        ["docker", "compose", *command],  # noqa: S607 - the Docker of the machine
        input=stdin,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _limit_cpus() -> None:
    for service in ("postgres", "backend"):
        container = _compose("ps", "--quiet", service)
        command = ["docker", "update", "--cpuset-cpus", CPUS, container]
        subprocess.run(command, check=True, capture_output=True)


def _admin() -> httpx.Client:
    client = httpx.Client(
        base_url=f"{API}/api/v1",
        headers={"X-Qorvexa-CSRF": "1", "Origin": DASHBOARD},
        timeout=30,
    )
    credentials = {
        "email": os.environ["QORVEXA_E2E_EMAIL"],
        "password": os.environ["QORVEXA_E2E_PASSWORD"],
    }
    client.post("/auth/login", json=credentials).raise_for_status()
    return client


def _create(admin: httpx.Client, path: str, name: str) -> dict[str, Any]:
    created: dict[str, Any] = admin.post(path, json={"name": name}).raise_for_status().json()
    return created


def _span(trace_id: str, parent: str | None) -> dict[str, Any]:
    start = datetime.now(UTC)
    llm = {
        "provider": "openai",
        "model": "gpt-5.4-mini",
        "usage": {"input_tokens": 1200, "output_tokens": 300, "cached_input_tokens": 200},
    }
    return {
        "event_type": "span",
        "event_id": str(uuid.uuid4()),
        "trace_id": trace_id,
        "span_id": secrets.token_hex(8),
        "parent_span_id": parent,
        "kind": "llm" if parent else "trace",
        "name": "chat" if parent else "answer",
        "start_time": start.isoformat(),
        "end_time": (start + timedelta(milliseconds=250)).isoformat(),
        "duration_ms": 250.0,
        "status": "success",
        "error": None,
        "agent_name": "support-agent",
        "workflow_name": "support",
        "llm": llm if parent else None,
        "metadata": {"customer": "42"},
    }


def _batch() -> dict[str, Any]:
    """Traces of ten spans: a root and nine priced LLM calls."""
    records = []
    for _ in range(BATCH // 10):
        trace_id = secrets.token_hex(16)
        root = _span(trace_id, None)
        records += [root, *(_span(trace_id, str(root["span_id"])) for _ in range(9))]
    return {"schema_version": 1, "sdk": {"name": "benchmark", "version": "0"}, "records": records}


def _send(secret: str, until: float) -> list[float]:
    times = []
    with httpx.Client(headers={"Authorization": f"Bearer {secret}"}, timeout=30) as client:
        while time.perf_counter() < until:
            body = _batch()
            started = time.perf_counter()
            answer = client.post(f"{API}/api/v1/events/batch", json=body).raise_for_status().json()
            times.append(time.perf_counter() - started)
            if answer["accepted"] != BATCH:
                raise RuntimeError(f"rejected: {answer['rejected'][:1]}")
    return times


def _p95(times: list[float]) -> float:
    return statistics.quantiles(times, n=20)[-1] * 1000


def measure_ingestion(admin: httpx.Client) -> bool:
    project = _create(admin, "/projects", "Ingestion")
    secret = _create(admin, f"/projects/{project['id']}/keys", "benchmark")["secret"]
    started = time.perf_counter()
    with ThreadPoolExecutor(SENDERS) as pool:
        sent = pool.map(_send, [secret] * SENDERS, [started + SECONDS] * SENDERS)
        times = [seconds for sender in sent for seconds in sender]
    rate = len(times) * BATCH / (time.perf_counter() - started)
    print(f"| Ingestion, {SENDERS} clients, {BATCH} spans each request | {rate:,.0f} spans/s |")
    print(f"| One of those requests, P95 | {_p95(times):,.0f} ms |")
    return rate >= MIN_SPANS_PER_SECOND


def _seed(project_id: str) -> None:
    psql = ["psql", "-q", "-U", "qorvexa", "-v", "ON_ERROR_STOP=1", "-v", f"project={project_id}"]
    _compose(
        "exec", "-T", "postgres", *psql, stdin=Path(__file__).with_name("seed.sql").read_text()
    )


def measure_queries(admin: httpx.Client) -> bool:
    project_id = str(_create(admin, "/projects", "Queries")["id"])
    _seed(project_id)
    trace = f"/traces/{100:032x}"
    paths: dict[str, dict[str, str]] = {f"/analytics/{section}": {} for section in SECTIONS} | {
        "/traces": {},
        "/traces?status=error&agent=agent-3": {"status": "error", "agent": "agent-3"},
        "/traces/{trace_id}": {},
        "/traces/{trace_id}/spans": {},
    }
    fast = True
    for label, filters in paths.items():
        path = label.split("?")[0].replace("/traces/{trace_id}", trace)
        times = []
        for _ in range(REPEATS):
            started = time.perf_counter()
            admin.get(path, params={"project_id": project_id, **filters}).raise_for_status()
            times.append(time.perf_counter() - started)
        print(f"| `GET {label}`, P95 | {_p95(times):,.0f} ms |")
        fast = fast and _p95(times) < MAX_P95_MS
    return fast


def main() -> None:
    _limit_cpus()
    print("| Measure | Result |\n|---|---|")
    admin = _admin()
    results = [measure_ingestion(admin), measure_queries(admin)]
    if not all(results):
        sys.exit("A target of docs/ARCHITECTURE.md §8 was not met")


if __name__ == "__main__":
    main()
