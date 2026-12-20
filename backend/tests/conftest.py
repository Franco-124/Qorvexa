from collections.abc import AsyncIterator, Iterator

import pytest
from alembic import command
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.core.config import Settings
from app.main import create_app
from tests.db import TEST_DATABASE_URL, alembic_config, temporary_database

# Port 1 refuses connections at once, so "database down" tests do not wait for a timeout.
UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://qorvexa:unused@127.0.0.1:1/qorvexa"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def settings() -> Settings:
    return Settings(database_url=SecretStr(UNREACHABLE_DATABASE_URL))


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def server_database_url() -> str:
    if TEST_DATABASE_URL is None:
        pytest.skip("QORVEXA_TEST_DATABASE_URL not set")
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def migrated_database_url(server_database_url: str) -> Iterator[str]:
    """A throwaway database at the latest migration, shared by the session."""
    with temporary_database(server_database_url) as url:
        command.upgrade(alembic_config(url), "head")
        yield url


@pytest.fixture
async def connection(migrated_database_url: str) -> AsyncIterator[AsyncConnection]:
    """A connection inside a transaction that is rolled back after the test."""
    engine = create_async_engine(migrated_database_url)
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            yield conn
            await transaction.rollback()
    finally:
        await engine.dispose()
