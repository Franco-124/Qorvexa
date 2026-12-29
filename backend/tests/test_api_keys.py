"""API key format, verification, cache and revocation (ADR 0006, DATA_MODEL §3)."""

import hashlib
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.auth.api_keys import ApiKeyCache, IngestionKey, new_api_key
from app.auth.dependencies import CurrentIngestionKey
from tests.admin import admin_client, create_admin, log_in, run_sql

WHO = "/test/whoami"
WORKSPACE = "00000000-0000-7000-8000-000000000001"


def _insert_key(url: str, *, idle_seconds: int | None = None) -> tuple[uuid.UUID, uuid.UUID, str]:
    """Insert a project with one key. Returns (project id, key id, full key)."""
    project_id, key_id, key = uuid.uuid4(), uuid.uuid4(), new_api_key()
    run_sql(
        url,
        "INSERT INTO projects (id, workspace_id, name, slug) VALUES (:id, :ws, 'p', :slug)",
        id=project_id,
        ws=uuid.UUID(WORKSPACE),
        slug=project_id.hex,
    )
    run_sql(
        url,
        "INSERT INTO api_keys (id, project_id, name, prefix, secret_hash, last_used_at) "
        "VALUES (:id, :project_id, 'k', :prefix, :hash, now() - make_interval(secs => :idle))",
        id=key_id,
        project_id=project_id,
        prefix=key.prefix,
        hash=hashlib.sha256(key.secret.encode()).digest(),
        idle=idle_seconds,
    )
    return project_id, key_id, key.secret


@pytest.fixture
def client(migrated_database_url: str) -> Iterator[TestClient]:
    """The app plus one route in the ingestion realm that echoes the verified key."""
    with admin_client(migrated_database_url) as test_client:
        app = test_client.app
        assert isinstance(app, FastAPI)

        @app.get(WHO)
        async def whoami(key: CurrentIngestionKey) -> dict[str, str]:
            return {"project_id": str(key.project_id), "key_id": str(key.key_id)}

        yield test_client


def _status(client: TestClient, authorization: str | None) -> int:
    headers = {} if authorization is None else {"Authorization": authorization}
    return client.get(WHO, headers=headers).status_code


def test_new_keys_have_the_documented_format_and_are_unique() -> None:
    first, second = new_api_key(), new_api_key()

    assert re.fullmatch(r"qvx_[A-Za-z0-9]{8}_[A-Za-z0-9]{43}", first.secret)
    assert first.secret.split("_")[1] == first.prefix
    assert first.secret != second.secret
    assert first.secret not in repr(first)


def test_a_valid_key_resolves_to_its_project(
    client: TestClient, migrated_database_url: str
) -> None:
    project_id, key_id, secret = _insert_key(migrated_database_url)

    response = client.get(WHO, headers={"Authorization": f"bearer {secret}"})

    assert response.json() == {"project_id": str(project_id), "key_id": str(key_id)}


def test_invalid_credentials_all_look_the_same(
    client: TestClient, migrated_database_url: str
) -> None:
    _, _, secret = _insert_key(migrated_database_url)
    unknown = new_api_key().secret
    wrong_secret = secret[:13] + unknown[13:]
    bad = [None, "", secret, f"Basic {secret}", "Bearer ", f"Bearer {secret}x"]

    codes = {_status(client, value) for value in bad}
    response = client.get(WHO, headers={"Authorization": f"Bearer {wrong_secret}"})

    assert codes == {401}
    assert _status(client, f"Bearer {unknown}") == 401
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Invalid API key."


def test_an_admin_session_is_not_an_ingestion_credential(
    client: TestClient, migrated_database_url: str
) -> None:
    token = log_in(client, create_admin(migrated_database_url))

    assert _status(client, None) == 401
    assert _status(client, f"Bearer {token}") == 401


def test_a_revoked_key_is_rejected(client: TestClient, migrated_database_url: str) -> None:
    _, key_id, secret = _insert_key(migrated_database_url)
    run_sql(migrated_database_url, "UPDATE api_keys SET revoked_at = now() WHERE id=:i", i=key_id)

    assert _status(client, f"Bearer {secret}") == 401


def test_repeated_requests_use_the_cache(client: TestClient, migrated_database_url: str) -> None:
    _, _, secret = _insert_key(migrated_database_url)
    app = client.app
    assert isinstance(app, FastAPI)
    assert _status(client, f"Bearer {secret}") == 200
    statements: list[str] = []
    event.listen(
        app.state.engine.sync_engine,
        "before_cursor_execute",
        lambda *args: statements.append(args[2]),
    )

    assert _status(client, f"Bearer {secret}") == 200
    assert statements == []


@pytest.mark.parametrize(("idle_seconds", "touched"), [(None, True), (120, True), (20, False)])
def test_last_use_is_written_at_most_once_per_minute(
    client: TestClient, migrated_database_url: str, idle_seconds: int | None, touched: bool
) -> None:
    _, key_id, secret = _insert_key(migrated_database_url, idle_seconds=idle_seconds)

    assert _status(client, f"Bearer {secret}") == 200

    rows = run_sql(
        migrated_database_url,
        "SELECT last_used_at > now() - interval '15 seconds' FROM api_keys WHERE id = :id",
        id=key_id,
    )
    assert rows == [(touched,)]


NOW = datetime(2026, 12, 29, tzinfo=UTC)
KEY = IngestionKey(key_id=uuid.uuid4(), project_id=uuid.uuid4())


def test_cached_keys_expire_after_a_minute() -> None:
    cache = ApiKeyCache()
    cache.put(b"h", KEY, NOW, cache.generation)

    assert cache.get(b"h", NOW + timedelta(seconds=59)) == KEY
    assert cache.get(b"h", NOW + timedelta(seconds=60)) is None


def test_clearing_the_cache_also_discards_lookups_in_flight() -> None:
    """A lookup that read the key before its revocation must not cache it afterwards."""
    cache = ApiKeyCache()
    cache.put(b"old", KEY, NOW, cache.generation)
    generation = cache.generation

    cache.clear()
    cache.put(b"in flight", KEY, NOW, generation)

    assert cache.get(b"old", NOW) is None
    assert cache.get(b"in flight", NOW) is None
