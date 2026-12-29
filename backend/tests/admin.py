"""Helpers for tests that talk to the admin API with a real session."""

import asyncio
import uuid

from fastapi.testclient import TestClient
from pydantic import AnyHttpUrl, SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.auth.passwords import hash_password
from app.core.config import Settings
from app.main import create_app

PASSWORD = "correct-horse-battery"
LOGIN = "/api/v1/auth/login"
CSRF = {"X-Qorvexa-CSRF": "1"}


def run_sql(url: str, statement: str, **params: object) -> list[tuple[object, ...]]:
    """Run one committed statement and return its rows, if any."""

    async def run() -> list[tuple[object, ...]]:
        engine = create_async_engine(url)
        try:
            async with engine.begin() as connection:
                result = await connection.execute(text(statement), params)
                return [tuple(row) for row in result] if result.returns_rows else []
        finally:
            await engine.dispose()

    return asyncio.run(run())


def create_admin(url: str) -> str:
    """Insert a fresh admin with ``PASSWORD`` and return its email."""
    address = f"admin-{uuid.uuid4().hex[:8]}@example.com"
    run_sql(
        url,
        "INSERT INTO users (id, email, password_hash, is_admin, password_changed_at) "
        "VALUES (:id, :email, :hash, true, now() - interval '1 day')",
        id=uuid.uuid4(),
        email=address,
        hash=hash_password(PASSWORD),
    )
    return address


def admin_client(
    url: str, public_url: str = "http://localhost:3000", *, csrf: bool = True
) -> TestClient:
    """A client like the dashboard: it sends the CSRF header unless ``csrf=False``."""
    settings = Settings(database_url=SecretStr(url), public_url=AnyHttpUrl(public_url))
    headers = CSRF if csrf else {}
    return TestClient(create_app(settings), raise_server_exceptions=False, headers=headers)


def log_in(client: TestClient, email: str, password: str = PASSWORD) -> str:
    response = client.post(LOGIN, json={"email": email, "password": password})
    assert response.status_code == 204, response.text
    return str(response.cookies["qorvexa_session"])
