"""Admin login, sessions and password change over HTTP (API_CONTRACTS §3, ADR 0006)."""

import asyncio
import hashlib
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import AnyHttpUrl, SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.auth.passwords import hash_password
from app.core.config import Settings
from app.main import create_app

PASSWORD = "correct-horse-battery"
LOGIN = "/api/v1/auth/login"


def _sql(url: str, statement: str, **params: object) -> list[tuple[object, ...]]:
    async def run() -> list[tuple[object, ...]]:
        engine = create_async_engine(url)
        try:
            async with engine.begin() as connection:
                result = await connection.execute(text(statement), params)
                return [tuple(row) for row in result] if result.returns_rows else []
        finally:
            await engine.dispose()

    return asyncio.run(run())


@pytest.fixture
def email(migrated_database_url: str) -> str:
    """A fresh admin per test, in the shared migrated database."""
    address = f"admin-{uuid.uuid4().hex[:8]}@example.com"
    _sql(
        migrated_database_url,
        "INSERT INTO users (id, email, password_hash, is_admin, password_changed_at) "
        "VALUES (:id, :email, :hash, true, now() - interval '1 day')",
        id=uuid.uuid4(),
        email=address,
        hash=hash_password(PASSWORD),
    )
    return address


def _client(url: str, public_url: str = "http://localhost:3000") -> TestClient:
    settings = Settings(database_url=SecretStr(url), public_url=AnyHttpUrl(public_url))
    return TestClient(create_app(settings), raise_server_exceptions=False)


@pytest.fixture
def client(migrated_database_url: str) -> Iterator[TestClient]:
    with _client(migrated_database_url) as test_client:
        yield test_client


def _login(client: TestClient, email: str, password: str = PASSWORD) -> str:
    response = client.post(LOGIN, json={"email": email, "password": password})
    assert response.status_code == 204, response.text
    return str(response.cookies["qorvexa_session"])


def test_login_sets_an_http_only_lax_session_cookie(client: TestClient, email: str) -> None:
    response = client.post(LOGIN, json={"email": email.upper(), "password": PASSWORD})

    cookie = response.headers["set-cookie"].lower()
    assert response.status_code == 204
    assert "qorvexa_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "secure" not in cookie


def test_cookie_is_secure_when_served_over_https(migrated_database_url: str, email: str) -> None:
    with _client(migrated_database_url, "https://qorvexa.example.com") as client:
        response = client.post(LOGIN, json={"email": email, "password": PASSWORD})

    assert "secure" in response.headers["set-cookie"].lower()


def test_only_the_token_hash_is_stored(
    client: TestClient, email: str, migrated_database_url: str
) -> None:
    token = _login(client, email)

    stored = _sql(
        migrated_database_url,
        "SELECT s.token_hash, u.last_login_at IS NOT NULL FROM sessions s "
        "JOIN users u ON u.id = s.user_id WHERE u.email = :email",
        email=email,
    )
    assert stored == [(hashlib.sha256(token.encode()).digest(), True)]


@pytest.mark.parametrize("which", ["wrong password", "unknown email"])
def test_failed_logins_look_the_same(client: TestClient, email: str, which: str) -> None:
    body = (
        {"email": email, "password": "wrong-horse-battery"}
        if which == "wrong password"
        else {"email": "nobody@example.com", "password": PASSWORD}
    )

    response = client.post(LOGIN, json=body)

    assert response.status_code == 401
    assert response.json()["error"] == {
        "code": "unauthenticated",
        "message": "Invalid email or password.",
        "details": [],
    }
    assert "set-cookie" not in response.headers
