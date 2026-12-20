"""Admin login, sessions and password change over HTTP (API_CONTRACTS §3, ADR 0006)."""

import asyncio
import hashlib
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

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
ME = "/api/v1/auth/me"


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


def test_me_returns_the_admin(client: TestClient, email: str) -> None:
    _login(client, email)

    response = client.get(ME)

    assert response.status_code == 200
    assert response.json()["email"] == email
    assert response.json()["is_admin"] is True


@pytest.mark.parametrize("cookie", [None, "not-a-real-token"])
def test_me_requires_a_valid_session(client: TestClient, cookie: str | None) -> None:
    if cookie is not None:
        client.cookies.set("qorvexa_session", cookie)

    response = client.get(ME)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_logout_revokes_the_session_and_clears_the_cookie(client: TestClient, email: str) -> None:
    token = _login(client, email)

    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 204
    assert 'qorvexa_session=""' in response.headers["set-cookie"]
    client.cookies.clear()
    client.cookies.set("qorvexa_session", token)
    assert client.get(ME).status_code == 401


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("last_seen_at", datetime.now(UTC) - timedelta(hours=12, seconds=1)),
        ("expires_at", datetime.now(UTC) - timedelta(seconds=1)),
    ],
    ids=["idle timeout", "absolute expiry"],
)
def test_expired_sessions_are_rejected(
    client: TestClient, email: str, migrated_database_url: str, column: str, value: datetime
) -> None:
    token = _login(client, email)
    _sql(
        migrated_database_url,
        f"UPDATE sessions SET {column} = :value WHERE token_hash = :hash",  # noqa: S608
        value=value,
        hash=hashlib.sha256(token.encode()).digest(),
    )

    assert client.get(ME).status_code == 401


def test_api_key_is_not_an_admin_credential(client: TestClient) -> None:
    response = client.get(ME, headers={"Authorization": "Bearer qvx_a1B2c3D4_secret"})

    assert response.status_code == 401
