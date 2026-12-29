"""Bodies are limited while they are read, whatever length they declare."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.body import read_json_body
from app.core.errors import register_error_handlers

JSON = {"Content-Type": "application/json"}


@pytest.fixture
def echo() -> Iterator[TestClient]:
    app = FastAPI()
    register_error_handlers(app)

    @app.post("/")
    async def length(request: Request) -> int:
        return len(await read_json_body(request, 10))

    with TestClient(app) as client:
        yield client


def test_a_body_at_the_limit_is_read(echo: TestClient) -> None:
    headers = {"Content-Type": "Application/JSON; charset=utf-8"}

    assert echo.post("/", content=b"x" * 10, headers=headers).json() == 10


@pytest.mark.parametrize("chunks", [[b"x" * 11], [b"x" * 6, b"x" * 6]])
def test_a_larger_body_is_refused(echo: TestClient, chunks: list[bytes]) -> None:
    for content in (b"".join(chunks), iter(chunks)):  # with and without Content-Length
        response = echo.post("/", content=content, headers=JSON)

        assert response.status_code == 413
        assert response.json()["error"]["code"] == "payload_too_large"


@pytest.mark.parametrize("headers", [{}, {"Content-Type": "text/plain"}])
def test_other_content_types_are_refused(echo: TestClient, headers: dict[str, str]) -> None:
    assert echo.post("/", content=b"{}", headers=headers).status_code == 415
