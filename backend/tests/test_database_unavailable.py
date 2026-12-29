"""A database that cannot be reached is ``503``, so that the SDK keeps the batch and retries."""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.auth.api_keys import new_api_key
from app.auth.cli import main
from app.auth.dependencies import CurrentIngestionKey
from app.core.config import Settings
from app.core.database import create_engine, create_session_factory, transaction
from app.core.errors import ApiError, ErrorCode
from app.main import create_app
from tests.conftest import UNREACHABLE_DATABASE_URL


def test_requests_that_need_the_database_are_unavailable(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/test/key")
    async def key(key: CurrentIngestionKey) -> str:
        return str(key.key_id)

    with TestClient(app, raise_server_exceptions=False) as client:
        headers = {"Authorization": f"Bearer {new_api_key().secret}"}
        response = client.get("/test/key", headers=headers)

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "unavailable",
        "message": "Database unavailable.",
        "details": [],
    }


def test_bootstrap_fails_with_a_clean_log(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", UNREACHABLE_DATABASE_URL)
    monkeypatch.setenv("QORVEXA_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("QORVEXA_ADMIN_PASSWORD", "correct-horse-battery")

    assert main(["bootstrap"]) == 1

    captured = capfd.readouterr()
    logs = captured.out + captured.err
    assert "admin_bootstrap_failed" in logs
    assert "Database unavailable." in logs
    assert "127.0.0.1" not in logs


@pytest.mark.anyio
async def test_a_connection_lost_midway_is_unavailable(migrated_database_url: str) -> None:
    engine = create_engine(Settings(database_url=SecretStr(migrated_database_url)))
    factory = create_session_factory(engine)

    async def run(statement: str) -> None:
        async with transaction(factory) as session:
            await session.execute(text(statement))

    try:
        with pytest.raises(ApiError) as caught:
            await run("SELECT pg_terminate_backend(pg_backend_pid())")
        with pytest.raises(ProgrammingError):  # other database errors stay visible
            await run("SELECT nope")
    finally:
        await engine.dispose()

    assert caught.value.code == ErrorCode.UNAVAILABLE
