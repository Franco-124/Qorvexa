"""Time range, common filters and cursors shared by the read endpoints (API_CONTRACTS §1.3-1.4)."""

import base64
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import ApiError, ErrorCode, register_error_handlers
from app.core.pagination import Cursor, decode_cursor, encode_cursor
from app.core.query import CommonFilters, SelectedRange
from app.projects.dependencies import SelectedProject
from tests.admin import admin_client, create_admin, log_in


@pytest.fixture
def echo() -> Iterator[TestClient]:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/range")
    async def show_range(selected: SelectedRange) -> tuple[datetime, datetime]:
        return selected.start, selected.end

    @app.get("/filters")
    async def show_filters(filters: CommonFilters) -> dict[str, Any]:
        return {"agent": filters.agent, "metadata": dict(filters.metadata)}

    @app.get("/sort")
    async def show_sort(sort: Literal["a", "b"], number: int = 0) -> str:
        return sort

    with TestClient(app) as client:
        yield client


def _range(echo: TestClient, **params: str) -> tuple[datetime, datetime]:
    response = echo.get("/range", params=params)
    assert response.status_code == 200, response.text
    start, end = response.json()
    return datetime.fromisoformat(start), datetime.fromisoformat(end)


def test_the_default_range_is_the_last_24_hours(echo: TestClient) -> None:
    start, end = _range(echo)

    assert end - start == timedelta(hours=24)
    assert abs(datetime.now(UTC) - end) < timedelta(seconds=30)


def test_half_open_ranges_are_completed(echo: TestClient) -> None:
    start, end = _range(echo, to="2026-12-15T12:00:00+02:00")
    assert (start, end) == (
        datetime(2026, 12, 14, 10, tzinfo=UTC),
        datetime(2026, 12, 15, 10, tzinfo=UTC),
    )

    yesterday = datetime.now(UTC) - timedelta(days=2)
    start, end = _range(echo, **{"from": yesterday.isoformat()})
    assert start == yesterday
    assert end > yesterday + timedelta(days=1)


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-12-15T12:00:00Z", "to": "2026-12-15T12:00:00Z"},
        {"from": "2026-01-01T00:00:00Z", "to": "2026-04-01T00:00:01Z"},
        {"from": "2026-12-15T12:00:00"},
        {"to": "0001-01-01T00:00:00Z"},
        {"to": "0001-01-01T00:00:00+20:00"},
    ],
)
def test_invalid_ranges_are_refused(echo: TestClient, params: dict[str, str]) -> None:
    response = echo.get("/range", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["details"]


def test_metadata_filters_are_read_from_their_prefix(echo: TestClient) -> None:
    params = {"agent": "support", "metadata.tier": "gold", "metadata.a.b": "", "other": "x"}

    assert echo.get("/filters", params=params).json() == {
        "agent": "support",
        "metadata": {"tier": "gold", "a.b": ""},
    }


@pytest.mark.parametrize(
    "params",
    [
        {f"metadata.k{i}": "v" for i in range(6)},
        {"metadata.": "v"},
        {"metadata." + "k" * 65: "v"},
        {"metadata.k": "\x00"},
        {"agent": "\x00"},
        {"model": ""},
    ],
)
def test_invalid_filters_are_refused(echo: TestClient, params: dict[str, str]) -> None:
    assert echo.get("/filters", params=params).status_code == 422


def test_unknown_values_of_a_fixed_list_are_a_bad_request(echo: TestClient) -> None:
    unknown = echo.get("/sort", params={"sort": "c"})

    assert (unknown.status_code, unknown.json()["error"]["code"]) == (400, "bad_request")
    assert unknown.json()["error"]["details"][0]["field"] == "sort"
    assert echo.get("/sort", params={"sort": "a", "number": "x"}).status_code == 422


def test_cursors_survive_a_round_trip() -> None:
    cursor = Cursor(sort="-cost", value="0.1", id="ab")

    assert decode_cursor(encode_cursor(cursor), "-cost") == cursor


def _encoded(value: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode()


@pytest.mark.parametrize(
    "text",
    [
        "",
        "%",
        "é",
        "A" * 5000,
        _encoded([]),
        _encoded({"s": "-cost"}),
        _encoded({"s": "x", "v": "1", "i": "a"}),
        _encoded({"s": "-cost", "v": 1, "i": "a"}),
    ],
)
def test_broken_cursors_are_a_bad_request(text: str) -> None:
    with pytest.raises(ApiError) as caught:
        decode_cursor(text, "-cost")

    assert caught.value.code == ErrorCode.BAD_REQUEST


def test_a_project_must_be_selected_and_live(migrated_database_url: str) -> None:
    with admin_client(migrated_database_url) as client:
        app = client.app
        assert isinstance(app, FastAPI)

        @app.get("/test/project")
        async def selected(project_id: SelectedProject) -> str:
            return str(project_id)

        def status(project_id: str) -> int:
            return client.get("/test/project", params={"project_id": project_id}).status_code

        assert status(str(uuid.uuid4())) == 401
        log_in(client, create_admin(migrated_database_url))
        project_id = client.post("/api/v1/projects", json={"name": uuid.uuid4().hex}).json()["id"]
        assert status(project_id) == 200
        assert client.get("/test/project").status_code == 422
        assert status(str(uuid.uuid4())) == 404
        client.delete(f"/api/v1/projects/{project_id}")
        assert status(project_id) == 404
