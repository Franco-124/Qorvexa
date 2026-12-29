"""Project management over HTTP (API_CONTRACTS §4, DATA_MODEL §3 and §6.2)."""

import re
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tests.admin import admin_client, create_admin, log_in, run_sql

PROJECTS = "/api/v1/projects"


@pytest.fixture
def client(migrated_database_url: str) -> Iterator[TestClient]:
    with admin_client(migrated_database_url) as test_client:
        log_in(test_client, create_admin(migrated_database_url))
        yield test_client


@pytest.fixture
def tag() -> str:
    """Makes names and slugs unique: tests share one database and commit their rows."""
    return uuid.uuid4().hex[:8]


def _create(client: TestClient, **body: object) -> dict[str, object]:
    response = client.post(PROJECTS, json=body)
    assert response.status_code == 201, response.text
    return dict(response.json())


def _listed_ids(client: TestClient) -> list[object]:
    response = client.get(PROJECTS)
    assert response.status_code == 200
    return [project["id"] for project in response.json()["data"]]


def _error_fields(client: TestClient, method: str, url: str, body: object) -> list[str]:
    response = client.request(method, url, json=body)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "validation_error"
    return [detail["field"] for detail in response.json()["error"]["details"]]


def test_create_applies_the_defaults(client: TestClient, tag: str) -> None:
    project = _create(client, name=f"  Support Agent {tag}  ")

    timestamps = [project.pop("created_at"), project.pop("updated_at")]
    assert uuid.UUID(str(project.pop("id"))).version == 7
    assert project == {
        "name": f"Support Agent {tag}",
        "slug": f"support-agent-{tag}",
        "content_capture_enabled": False,
        "retention_days": None,
        "effective_retention_days": 30,
    }
    assert timestamps[0] == timestamps[1]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z", str(timestamps[0]))


def test_create_keeps_explicit_values(client: TestClient, tag: str) -> None:
    body = {
        "name": "Bot",
        "slug": f"bot-{tag}",
        "content_capture_enabled": True,
        "retention_days": 0,
    }

    project = _create(client, **body)

    assert project.items() >= {**body, "effective_retention_days": 0}.items()
    assert client.get(f"{PROJECTS}/{project['id']}").json() == project


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Atención al Cliente {}", "atencion-al-cliente-{}"),
        ("--R&D / {} !", "r-d-{}"),
        ("{} " + "x" * 54 + " yz", "{}-" + "x" * 54),
    ],
)
def test_slug_is_generated_from_the_name(
    client: TestClient, tag: str, name: str, slug: str
) -> None:
    assert _create(client, name=name.format(tag))["slug"] == slug.format(tag)


def test_a_name_without_latin_characters_needs_an_explicit_slug(
    client: TestClient, tag: str
) -> None:
    assert _error_fields(client, "POST", PROJECTS, {"name": "プロジェクト"}) == ["slug"]
    assert _create(client, name="プロジェクト", slug=tag)["name"] == "プロジェクト"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", "   "),
        ("name", "x" * 121),
        ("name", "nul\u0000byte"),
        ("name", None),
        ("slug", "Upper"),
        ("slug", "-leading"),
        ("slug", "x" * 65),
        ("slug", "line\n"),
        ("content_capture_enabled", "yes"),
        ("content_capture_enabled", None),
        ("retention_days", -1),
        ("retention_days", 3651),
        ("retention_days", True),
    ],
)
def test_invalid_fields_are_rejected(
    client: TestClient, tag: str, field: str, value: object
) -> None:
    project = _create(client, name=tag)

    assert _error_fields(client, "POST", PROJECTS, {"name": "ok", field: value}) == [field]
    url = f"{PROJECTS}/{project['id']}"
    assert _error_fields(client, "PATCH", url, {field: value}) == [field]
    assert client.get(url).json() == project


def test_duplicate_slugs_conflict(client: TestClient, tag: str) -> None:
    _create(client, name=tag)
    other = _create(client, name=f"other {tag}")

    created = client.post(PROJECTS, json={"name": tag})
    patched = client.patch(f"{PROJECTS}/{other['id']}", json={"slug": tag})

    for response in (created, patched):
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "conflict"
        assert response.json()["error"]["details"] == [{"field": "slug", "issue": "already in use"}]


def test_list_is_ordered_by_name_ignoring_case(client: TestClient, tag: str) -> None:
    second = _create(client, name=f"{tag} B")
    first = _create(client, name=f"{tag} a")

    ids = _listed_ids(client)

    assert ids.index(first["id"]) + 1 == ids.index(second["id"])


def test_patch_changes_only_the_sent_fields(client: TestClient, tag: str) -> None:
    project = _create(client, name=tag, retention_days=7)
    url = f"{PROJECTS}/{project['id']}"

    renamed = client.patch(url, json={"name": "Renamed", "content_capture_enabled": True})

    assert renamed.status_code == 200
    expected = {**project, "name": "Renamed", "content_capture_enabled": True}
    assert renamed.json() == {**expected, "updated_at": renamed.json()["updated_at"]}
    assert renamed.json()["updated_at"] > str(project["updated_at"])
    assert client.get(url).json() == renamed.json()


def test_patch_with_null_retention_restores_the_default(client: TestClient, tag: str) -> None:
    project = _create(client, name=tag, retention_days=7)

    patched = client.patch(f"{PROJECTS}/{project['id']}", json={"retention_days": None}).json()

    assert (patched["retention_days"], patched["effective_retention_days"]) == (None, 30)


def test_empty_patch_changes_nothing(client: TestClient, tag: str) -> None:
    project = _create(client, name=tag)

    response = client.patch(f"{PROJECTS}/{project['id']}", json={})

    assert (response.status_code, response.json()) == (200, project)


def test_delete_hides_the_project_and_revokes_its_keys(
    client: TestClient, tag: str, migrated_database_url: str
) -> None:
    project, other = _create(client, name=tag), _create(client, name=f"other {tag}")
    for owner in (project, other):
        run_sql(
            migrated_database_url,
            "INSERT INTO api_keys (id, project_id, name, prefix, secret_hash) "
            "VALUES (:id, :project_id, 'k', :prefix, sha256('x'))",
            id=uuid.uuid4(),
            project_id=uuid.UUID(str(owner["id"])),
            prefix=uuid.uuid4().hex[:8],
        )
    url = f"{PROJECTS}/{project['id']}"

    response = client.delete(url)

    assert (response.status_code, response.content) == (202, b"")
    assert client.get(url).status_code == 404
    assert client.patch(url, json={"name": "x"}).status_code == 404
    assert client.delete(url).status_code == 404
    assert project["id"] not in _listed_ids(client)
    rows = run_sql(
        migrated_database_url,
        "SELECT p.deleted_at IS NOT NULL, k.revoked_at = p.deleted_at FROM projects p "
        "JOIN api_keys k ON k.project_id = p.id WHERE p.name LIKE '%' || :tag ORDER BY p.name",
        tag=tag,
    )
    assert sorted(rows, key=str) == [(False, None), (True, True)]


def test_a_deleted_project_frees_its_slug(client: TestClient, tag: str) -> None:
    first = _create(client, name=tag)
    client.delete(f"{PROJECTS}/{first['id']}")

    assert _create(client, name=tag)["slug"] == first["slug"]


@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
def test_unknown_projects_are_not_found(client: TestClient, method: str) -> None:
    body = {"name": "x"} if method == "PATCH" else None

    response = client.request(method, f"{PROJECTS}/{uuid.uuid4()}", json=body)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    ("method", "path"),
    [("POST", ""), ("GET", ""), ("GET", "/{id}"), ("PATCH", "/{id}"), ("DELETE", "/{id}")],
)
def test_every_endpoint_requires_an_admin_session(
    migrated_database_url: str, method: str, path: str
) -> None:
    with admin_client(migrated_database_url) as anonymous:
        response = anonymous.request(method, PROJECTS + path.format(id=uuid.uuid4()), json={})

    assert response.status_code == 401
