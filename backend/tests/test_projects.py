"""Project management over HTTP (API_CONTRACTS §4, DATA_MODEL §3 and §6.2)."""

import re
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tests.admin import admin_client, create_admin, log_in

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
def test_invalid_fields_are_rejected(client: TestClient, field: str, value: object) -> None:
    assert _error_fields(client, "POST", PROJECTS, {"name": "ok", field: value}) == [field]


def test_duplicate_slugs_conflict(client: TestClient, tag: str) -> None:
    _create(client, name=tag)

    response = client.post(PROJECTS, json={"name": tag})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert response.json()["error"]["details"] == [{"field": "slug", "issue": "already in use"}]


def test_create_requires_an_admin_session(migrated_database_url: str) -> None:
    with admin_client(migrated_database_url) as anonymous:
        response = anonymous.post(PROJECTS, json={"name": "x"})

    assert response.status_code == 401
