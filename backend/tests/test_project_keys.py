"""API key management over HTTP (API_CONTRACTS §5)."""

import asyncio
import hashlib
import uuid
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.auth.dependencies import CurrentIngestionKey
from tests.admin import admin_client, create_admin, log_in, run_sql

PROJECTS = "/api/v1/projects"
WHO = "/test/whoami"


@pytest.fixture
def client(migrated_database_url: str) -> Iterator[TestClient]:
    with admin_client(migrated_database_url) as test_client:
        app = test_client.app
        assert isinstance(app, FastAPI)

        @app.get(WHO)
        async def whoami(key: CurrentIngestionKey) -> str:
            return str(key.project_id)

        log_in(test_client, create_admin(migrated_database_url))
        yield test_client


def _project(client: TestClient) -> str:
    response = client.post(PROJECTS, json={"name": uuid.uuid4().hex})
    assert response.status_code == 201
    return f"{PROJECTS}/{response.json()['id']}"


def _create_key(client: TestClient, project: str, name: str = "production-api") -> dict[str, str]:
    response = client.post(f"{project}/keys", json={"name": name})
    assert response.status_code == 201, response.text
    return dict(response.json())


def _accepted(client: TestClient, secret: str) -> bool:
    response = client.get(WHO, headers={"Authorization": f"Bearer {secret}"})
    return response.status_code == 200


def test_the_secret_is_shown_once_and_stored_hashed(
    client: TestClient, migrated_database_url: str
) -> None:
    project = _project(client)

    response = client.post(f"{project}/keys", json={"name": " production-api "})

    key = response.json()
    secret = key.pop("secret")
    assert response.headers["cache-control"] == "no-store"
    assert secret.startswith(f"qvx_{key['prefix']}_")
    assert key["name"] == "production-api"
    assert (key["last_used_at"], key["revoked_at"]) == (None, None)
    assert client.get(f"{project}/keys").json() == {"data": [key]}
    stored = run_sql(
        migrated_database_url,
        "SELECT secret_hash FROM api_keys WHERE id = :id",
        id=uuid.UUID(key["id"]),
    )
    assert stored == [(hashlib.sha256(secret.encode()).digest(),)]


def test_a_new_key_works_until_it_is_revoked(client: TestClient) -> None:
    project = _project(client)
    revoked, kept = _create_key(client, project), _create_key(client, project)
    assert _accepted(client, revoked["secret"])  # now it is cached

    response = client.delete(f"{project}/keys/{revoked['id']}")

    assert (response.status_code, response.content) == (204, b"")
    assert not _accepted(client, revoked["secret"])
    assert _accepted(client, kept["secret"])


def test_the_list_shows_newest_first_and_keeps_revoked_keys(client: TestClient) -> None:
    project = _project(client)
    first, second = _create_key(client, project, "a"), _create_key(client, project, "b")
    url = f"{project}/keys/{first['id']}"
    client.delete(url)

    listed = client.get(f"{project}/keys").json()["data"]
    again = client.delete(url)

    assert [key["id"] for key in listed] == [second["id"], first["id"]]
    assert listed[1]["revoked_at"] is not None
    assert again.status_code == 204
    assert client.get(f"{project}/keys").json()["data"] == listed  # the date does not move


def test_deleting_a_project_rejects_its_cached_keys(client: TestClient) -> None:
    project = _project(client)
    key = _create_key(client, project)
    assert _accepted(client, key["secret"])

    assert client.delete(project).status_code == 202

    assert not _accepted(client, key["secret"])
    assert client.get(f"{project}/keys").status_code == 404
    assert client.post(f"{project}/keys", json={"name": "x"}).status_code == 404
    assert client.delete(f"{project}/keys/{key['id']}").status_code == 404


def test_keys_of_another_project_are_not_found(client: TestClient) -> None:
    project, other = _project(client), _project(client)
    key = _create_key(client, other)

    for missing in (f"{project}/keys/{key['id']}", f"{project}/keys/{uuid.uuid4()}"):
        response = client.delete(missing)
        assert response.status_code == 404
        assert response.json()["error"]["message"] == "API key not found."
    assert _accepted(client, key["secret"])
    assert client.get(f"{project}/keys").json() == {"data": []}


@pytest.mark.parametrize("name", [None, "", "  ", "x" * 121, "nul\u0000byte"])
def test_invalid_names_are_rejected(client: TestClient, name: object) -> None:
    response = client.post(f"{_project(client)}/keys", json={"name": name})

    assert response.status_code == 422
    assert [d["field"] for d in response.json()["error"]["details"]] == ["name"]


def test_a_key_cannot_be_created_while_its_project_is_being_deleted(
    client: TestClient, migrated_database_url: str
) -> None:
    """Without a lock on the project, the new key would outlive it unrevoked."""
    project = _project(client)

    async def race() -> int:
        engine = create_async_engine(migrated_database_url)
        try:
            async with engine.begin() as connection:
                await connection.execute(
                    text("UPDATE projects SET deleted_at = now() WHERE id = :id"),
                    {"id": uuid.UUID(project.rsplit("/", 1)[1])},
                )
                creation = asyncio.create_task(
                    asyncio.to_thread(client.post, f"{project}/keys", json={"name": "late"})
                )
                done, _ = await asyncio.wait({creation}, timeout=0.5)
                assert not done, "the creation did not wait for the deletion"
            return (await creation).status_code
        finally:
            await engine.dispose()

    assert asyncio.run(race()) == 404


@pytest.mark.parametrize(("method", "path"), [("POST", ""), ("GET", ""), ("DELETE", "/{id}")])
def test_every_endpoint_requires_an_admin_session(
    client: TestClient, migrated_database_url: str, method: str, path: str
) -> None:
    project = _project(client)
    secret = _create_key(client, project)["secret"]
    url = f"{project}/keys" + path.format(id=uuid.uuid4())

    with admin_client(migrated_database_url) as anonymous:
        response = anonymous.request(
            method, url, json={"name": "x"}, headers={"Authorization": f"Bearer {secret}"}
        )

    assert response.status_code == 401
