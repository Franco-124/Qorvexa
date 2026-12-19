from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app

# Port 1 refuses connections at once, so "database down" tests do not wait for a timeout.
UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://qorvexa:unused@127.0.0.1:1/qorvexa"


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
