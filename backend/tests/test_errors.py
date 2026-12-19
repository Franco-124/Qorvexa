import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.core.errors import ApiError, ErrorCode


class Item(BaseModel):
    name: str = Field(min_length=1, max_length=120)


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    @app.post("/test/items")
    async def create_item(item: Item) -> Item:
        return item

    @app.get("/test/conflict")
    async def conflict() -> None:
        raise ApiError(ErrorCode.CONFLICT, "Slug already in use.")

    return app


def test_unknown_route_returns_not_found_shape(client: TestClient) -> None:
    response = client.get("/nope")

    assert response.status_code == 404
    body = response.json()
    assert body["error"] == {"code": "not_found", "message": "Not Found", "details": []}
    assert "request_id" in body


def test_api_error_maps_code_to_status(client: TestClient) -> None:
    response = client.get("/test/conflict")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert response.json()["error"]["message"] == "Slug already in use."


def test_validation_error_lists_fields_without_echoing_input(client: TestClient) -> None:
    response = client.post("/test/items", json={"name": "y" * 121})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert [detail["field"] for detail in error["details"]] == ["name"]
    assert "y" * 121 not in response.text


def test_malformed_json_is_bad_request(client: TestClient) -> None:
    response = client.post(
        "/test/items", content=b"{not json", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_method_not_allowed_keeps_contract_shape(client: TestClient) -> None:
    response = client.delete("/health")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "bad_request"
    assert response.headers["Allow"] == "GET"
