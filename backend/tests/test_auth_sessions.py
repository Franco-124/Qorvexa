"""Admin login, sessions and password change over HTTP (API_CONTRACTS §3, ADR 0006)."""

import hashlib
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from tests.admin import LOGIN, PASSWORD, admin_client, create_admin, log_in, run_sql

ME = "/api/v1/auth/me"


@pytest.fixture
def email(migrated_database_url: str) -> str:
    """A fresh admin per test, in the shared migrated database."""
    return create_admin(migrated_database_url)


@pytest.fixture
def client(migrated_database_url: str) -> Iterator[TestClient]:
    with admin_client(migrated_database_url) as test_client:
        yield test_client


def test_login_sets_an_http_only_lax_session_cookie(client: TestClient, email: str) -> None:
    response = client.post(LOGIN, json={"email": email.upper(), "password": PASSWORD})

    cookie = response.headers["set-cookie"].lower()
    assert response.status_code == 204
    assert "qorvexa_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "secure" not in cookie


def test_cookie_is_secure_when_served_over_https(migrated_database_url: str, email: str) -> None:
    with admin_client(migrated_database_url, "https://qorvexa.example.com") as client:
        response = client.post(LOGIN, json={"email": email, "password": PASSWORD})

    assert "secure" in response.headers["set-cookie"].lower()


def test_only_the_token_hash_is_stored(
    client: TestClient, email: str, migrated_database_url: str
) -> None:
    token = log_in(client, email)

    stored = run_sql(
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
    log_in(client, email)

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
    token = log_in(client, email)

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
    token = log_in(client, email)
    run_sql(
        migrated_database_url,
        f"UPDATE sessions SET {column} = :value WHERE token_hash = :hash",  # noqa: S608
        value=value,
        hash=hashlib.sha256(token.encode()).digest(),
    )

    assert client.get(ME).status_code == 401


def test_api_key_is_not_an_admin_credential(client: TestClient) -> None:
    response = client.get(ME, headers={"Authorization": "Bearer qvx_a1B2c3D4_secret"})

    assert response.status_code == 401


def test_password_change_rotates_every_session(
    client: TestClient, email: str, migrated_database_url: str
) -> None:
    old_token = log_in(client, email)
    with admin_client(migrated_database_url) as other_device:
        other_token = log_in(other_device, email)
        new_password = "a-brand-new-long-password"

        response = client.post(
            "/api/v1/auth/password",
            json={"current_password": PASSWORD, "new_password": new_password},
        )

        assert response.status_code == 204
        assert client.get(ME).status_code == 200
        assert other_device.get(ME).status_code == 401
        assert response.cookies["qorvexa_session"] not in {old_token, other_token}
        client.cookies.clear()
        client.cookies.set("qorvexa_session", old_token)
        assert client.get(ME).status_code == 401
        assert (
            other_device.post(LOGIN, json={"email": email, "password": PASSWORD}).status_code == 401
        )
        log_in(other_device, email, new_password)


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"current_password": "wrong-horse-battery", "new_password": "x" * 12}, "current_password"),
        ({"current_password": PASSWORD, "new_password": "x" * 11}, "new_password"),
        ({"current_password": PASSWORD, "new_password": "x" * 129}, "new_password"),
    ],
)
def test_password_change_rejects_invalid_input(
    client: TestClient, email: str, body: dict[str, str], field: str
) -> None:
    log_in(client, email)

    response = client.post("/api/v1/auth/password", json=body)

    assert response.status_code == 422
    assert [d["field"] for d in response.json()["error"]["details"]] == [field]
    assert client.get(ME).status_code == 200


def test_login_is_limited_per_email(client: TestClient, email: str) -> None:
    for _ in range(5):
        client.post(LOGIN, json={"email": email, "password": "wrong-horse-battery"})

    response = client.post(LOGIN, json={"email": email, "password": PASSWORD})

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert 1 <= int(response.headers["Retry-After"]) <= 60


def test_login_is_limited_per_client_address(client: TestClient) -> None:
    for attempt in range(5):
        client.post(LOGIN, json={"email": f"user{attempt}@example.com", "password": "x"})

    response = client.post(LOGIN, json={"email": "fresh@example.com", "password": "x"})

    assert response.status_code == 429


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/api/v1/auth/logout", None),
        (
            "POST",
            "/api/v1/auth/password",
            {"current_password": PASSWORD, "new_password": "a-brand-new-long-password"},
        ),
    ],
)
def test_state_changes_require_the_csrf_header(
    migrated_database_url: str, email: str, method: str, path: str, body: object
) -> None:
    with admin_client(migrated_database_url, csrf=False) as client:
        log_in(client, email)

        response = client.request(method, path, json=body)

        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"
        assert client.get(ME).status_code == 200


@pytest.mark.parametrize("origin", ["https://evil.example.com", "http://localhost:3001", "null"])
def test_state_changes_from_another_origin_are_rejected(
    client: TestClient, email: str, origin: str
) -> None:
    log_in(client, email)

    response = client.post("/api/v1/auth/logout", headers={"Origin": origin})

    assert response.status_code == 403
    assert client.get(ME).status_code == 200


@pytest.mark.parametrize("origin", ["http://localhost:3000", "HTTP://LOCALHOST:3000", None])
def test_state_changes_from_the_dashboard_origin_are_accepted(
    client: TestClient, email: str, origin: str | None
) -> None:
    log_in(client, email)
    headers = {} if origin is None else {"Origin": origin}

    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204


def test_default_port_of_the_public_url_matches_its_origin(
    migrated_database_url: str, email: str
) -> None:
    with admin_client(migrated_database_url, "https://qorvexa.example.com") as client:
        client.base_url = client.base_url.copy_with(scheme="https")
        log_in(client, email)

        response = client.post(
            "/api/v1/auth/logout", headers={"Origin": "https://qorvexa.example.com"}
        )

    assert response.status_code == 204


def test_reads_do_not_need_the_csrf_header(migrated_database_url: str, email: str) -> None:
    with admin_client(migrated_database_url, csrf=False) as client:
        log_in(client, email)

        assert client.get(ME).status_code == 200


def test_missing_session_is_401_even_without_the_csrf_header(migrated_database_url: str) -> None:
    with admin_client(migrated_database_url, csrf=False) as client:
        assert client.post("/api/v1/auth/logout").status_code == 401
