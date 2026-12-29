"""An admin that reads what an SDK stand-in sent, for tests of the read endpoints."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
from fastapi.testclient import TestClient

from tests.admin import admin_client, create_admin, log_in
from tests.ingestion import Sender, sender, span


@dataclass(frozen=True)
class Reader:
    client: TestClient
    sender: Sender

    def ask(self, path: str, **params: object) -> httpx2.Response:
        query = {"project_id": str(self.sender.project_id), **params}
        return self.client.get(path, params=query)  # type: ignore[arg-type]

    def get(self, path: str, **params: object) -> Any:  # noqa: ANN401
        response = self.ask(path, **params)
        assert response.status_code == 200, response.text
        return response.json()

    def add(self, *records: dict[str, Any]) -> None:
        response = self.sender.send(*records)
        assert response.json()["accepted"] == len(records), response.text


@contextmanager
def reader(url: str) -> Iterator[Reader]:
    with sender(url) as source, admin_client(url) as client:
        log_in(client, create_admin(url))
        yield Reader(client, source)


def timed_span(age_minutes: float = 1, duration: float = 0, **values: Any) -> dict[str, Any]:  # noqa: ANN401
    """A span that started ``age_minutes`` ago and took ``duration`` milliseconds."""
    start = datetime.now(UTC) - timedelta(minutes=age_minutes)
    end = start + timedelta(milliseconds=duration)
    times = {"start_time": start.isoformat(), "end_time": end.isoformat(), "duration_ms": duration}
    return span(**{**times, **values})


def call(
    cost: str | None = None,
    *,
    model: str = "gpt",
    provider: str = "openai",
    usage: dict[str, int] | None = None,
    failed: bool = False,
    **values: Any,  # noqa: ANN401
) -> dict[str, Any]:
    """An LLM span whose cost is ``cost``, or unavailable."""
    reported = None if cost is None else {"amount": cost, "currency": "USD"}
    llm = {"provider": provider, "model": model, "usage": usage, "reported_cost": reported}
    error = {"type": "Timeout", "message": None} if failed else None
    status = "error" if failed else "success"
    return timed_span(kind="llm", llm=llm, **{"status": status, "error": error, **values})
