"""Helpers for tests that send batches with a real API key."""

import json
import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx2
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.auth.api_keys import new_api_key
from app.auth.tokens import hash_token
from app.core.config import Settings
from app.main import create_app
from tests.admin import run_sql

BATCH_URL = "/api/v1/events/batch"


@dataclass(frozen=True)
class Sender:
    """An SDK stand-in: one project, one key."""

    client: TestClient
    url: str
    project_id: uuid.UUID

    def send(self, *records: object, path: str = BATCH_URL) -> httpx2.Response:
        sdk = {"name": "test-sdk", "version": "1.0"}
        body = {"schema_version": 1, "sdk": sdk, "records": records}
        return self.client.post(path, json=body)

    def rows(self, columns: str, table: str = "spans") -> list[tuple[Any, ...]]:
        statement = f"SELECT {columns} FROM {table} WHERE project_id = :id"  # noqa: S608
        return run_sql(self.url, statement, id=self.project_id)


@contextmanager
def sender(url: str, *, content: bool = False, **settings: Any) -> Iterator[Sender]:  # noqa: ANN401
    project_id, key = uuid.uuid4(), new_api_key()
    run_sql(
        url,
        "INSERT INTO projects (id, workspace_id, name, slug, content_capture_enabled) "
        "VALUES (:id, '00000000-0000-7000-8000-000000000001', 'p', :slug, :content)",
        id=project_id,
        slug=project_id.hex,
        content=content,
    )
    run_sql(
        url,
        "INSERT INTO api_keys (id, project_id, name, prefix, secret_hash) "
        "VALUES (:id, :project, 'k', :prefix, :hash)",
        id=uuid.uuid4(),
        project=project_id,
        prefix=key.prefix,
        hash=hash_token(key.secret),
    )
    app = create_app(Settings(database_url=SecretStr(url), **settings))
    headers = {"Authorization": f"Bearer {key.secret}"}
    with TestClient(app, raise_server_exceptions=False, headers=headers) as client:
        yield Sender(client, url, project_id)


def span(**values: object) -> dict[str, Any]:
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    record = {
        "event_type": "span",
        "event_id": str(uuid.uuid4()),
        "trace_id": secrets.token_hex(16),
        "span_id": secrets.token_hex(8),
        "parent_span_id": None,
        "kind": "trace",
        "name": "agent",
        "start_time": now,
        "end_time": now,
        "duration_ms": 0,
        "status": "success",
        "error": None,
    }
    return json.loads(json.dumps({**record, **values}))  # type: ignore[no-any-return]


def llm_span(model: str, usage: dict[str, int | None] | None, **llm: object) -> dict[str, Any]:
    return span(kind="llm", llm={"provider": "openai", "model": model, "usage": usage, **llm})
