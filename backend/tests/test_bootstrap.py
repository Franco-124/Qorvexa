"""Admin bootstrap (ADR 0006): create the admin once, refuse to run without one."""

import asyncio
from collections.abc import Iterator

import pytest
from alembic import command
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.auth.bootstrap import BootstrapError, bootstrap_admin
from app.auth.cli import main
from app.auth.passwords import verify_password
from app.core.database import create_session_factory
from tests.db import alembic_config, temporary_database

EMAIL = "Admin@Example.com"
PASSWORD = SecretStr("correct-horse-battery")


@pytest.fixture
def database_url(server_database_url: str) -> Iterator[str]:
    """A fresh migrated database per test: bootstrap depends on whether any admin exists."""
    with temporary_database(server_database_url) as url:
        command.upgrade(alembic_config(url), "head")
        yield url


def _bootstrap(url: str, email: str | None, password: SecretStr | None) -> bool:
    async def run() -> bool:
        engine = create_async_engine(url)
        try:
            return await bootstrap_admin(create_session_factory(engine), email, password)
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _users(url: str) -> list[tuple[str, str, bool]]:
    async def run() -> list[tuple[str, str, bool]]:
        engine = create_async_engine(url)
        try:
            async with engine.connect() as connection:
                rows = await connection.execute(
                    text("SELECT email, password_hash, is_admin FROM users")
                )
                return [(str(r.email), str(r.password_hash), bool(r.is_admin)) for r in rows]
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_creates_the_admin_when_none_exists(database_url: str) -> None:
    created = _bootstrap(database_url, EMAIL, PASSWORD)

    [(email, password_hash, is_admin)] = _users(database_url)
    assert created is True
    assert email == EMAIL
    assert is_admin is True
    assert verify_password(password_hash, PASSWORD.get_secret_value())


def test_later_runs_keep_the_existing_admin(database_url: str) -> None:
    _bootstrap(database_url, EMAIL, PASSWORD)

    created = _bootstrap(database_url, "other@example.com", SecretStr("another-long-password"))

    assert created is False
    assert [email for email, _, _ in _users(database_url)] == [EMAIL]


def test_variables_are_not_needed_once_an_admin_exists(database_url: str) -> None:
    _bootstrap(database_url, EMAIL, PASSWORD)

    assert _bootstrap(database_url, None, None) is False


@pytest.mark.parametrize(
    ("email", "password", "message"),
    [
        (None, PASSWORD, "QORVEXA_ADMIN_EMAIL"),
        ("not-an-email", PASSWORD, "QORVEXA_ADMIN_EMAIL"),
        (EMAIL, None, "QORVEXA_ADMIN_PASSWORD"),
        (EMAIL, SecretStr("short-11ch!"), "at least 12 characters"),
    ],
)
def test_refuses_without_an_admin_and_valid_variables(
    database_url: str, email: str | None, password: SecretStr | None, message: str
) -> None:
    with pytest.raises(BootstrapError, match=message):
        _bootstrap(database_url, email, password)

    assert _users(database_url) == []


def test_cli_creates_the_admin_and_never_prints_the_password(
    database_url: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", database_url)
    monkeypatch.setenv("QORVEXA_ADMIN_EMAIL", EMAIL)
    monkeypatch.setenv("QORVEXA_ADMIN_PASSWORD", PASSWORD.get_secret_value())

    exit_code = main(["bootstrap"])

    output = capsys.readouterr()
    assert exit_code == 0
    assert "admin_created" in output.out
    assert PASSWORD.get_secret_value() not in output.out + output.err
    assert len(_users(database_url)) == 1


def test_cli_fails_when_the_admin_cannot_be_created(
    database_url: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("QORVEXA_DATABASE_URL", database_url)
    monkeypatch.delenv("QORVEXA_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("QORVEXA_ADMIN_PASSWORD", raising=False)

    exit_code = main(["bootstrap"])

    assert exit_code == 1
    assert "QORVEXA_ADMIN_EMAIL" in capsys.readouterr().out


def test_cli_fails_cleanly_before_the_migrations_ran(
    server_database_url: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with temporary_database(server_database_url) as url:
        monkeypatch.setenv("QORVEXA_DATABASE_URL", url)

        exit_code = main(["bootstrap"])

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "admin_bootstrap_failed" in output
    assert "Traceback" not in output
