import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field, field_validator

from app.core.errors import ApiError, ErrorCode

ULID = re.compile(r"[0-9A-HJKMNP-TV-Z]{26}")


class Item(BaseModel):
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def _not_reserved(cls, name: str) -> str:
        if name == "reserved":
            raise ValueError("must not be reserved")
        return name


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    @app.post("/test/items")
    async def create_item(item: Item) -> Item:
        return item

    @app.get("/test/conflict")
    async def conflict() -> None:
        raise ApiError(ErrorCode.CONFLICT, "Slug already in use.")

    @app.get("/test/crash")
    async def crash() -> None:
        raise RuntimeError("secret internal detail")

    return app


@pytest.mark.parametrize("path", ["/health", "/api/v1/projects", "/nothing"])
def test_no_response_may_be_stored_or_read_as_another_type(client: TestClient, path: str) -> None:
    headers = client.get(path).headers

    assert headers["Cache-Control"] == "no-store"
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_responses_carry_a_generated_ulid_request_id(client: TestClient) -> None:
    response = client.get("/health")

    assert ULID.fullmatch(response.headers["X-Request-ID"])


def test_a_valid_client_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "client-id.42"})

    assert response.headers["X-Request-ID"] == "client-id.42"


@pytest.mark.parametrize("incoming", ["has space", "x" * 129, "line\tbreak", ""])
def test_an_invalid_client_request_id_is_replaced(client: TestClient, incoming: str) -> None:
    response = client.get("/health", headers={"X-Request-ID": incoming})

    assert ULID.fullmatch(response.headers["X-Request-ID"])


def test_unknown_route_returns_not_found_shape(client: TestClient) -> None:
    response = client.get("/nope")

    assert response.status_code == 404
    body = response.json()
    assert body["error"] == {"code": "not_found", "message": "Not Found", "details": []}
    assert body["request_id"] == response.headers["X-Request-ID"]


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


def test_the_message_of_our_own_rules_has_no_library_prefix(client: TestClient) -> None:
    response = client.post("/test/items", json={"name": "reserved"})

    details = response.json()["error"]["details"]
    assert details == [{"field": "name", "issue": "must not be reserved"}]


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


def test_unhandled_exception_is_internal_error_without_details(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    response = client.get("/test/crash")

    assert response.status_code == 500
    body = response.json()
    assert body["error"] == {
        "code": "internal_error",
        "message": "Internal server error.",
        "details": [],
    }
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert "secret internal detail" not in response.text
    assert any(record.getMessage() == "unhandled_error" for record in caplog.records)
