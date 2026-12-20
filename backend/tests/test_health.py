import os

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.core.version import app_version
from app.main import create_app

TEST_DATABASE_URL = os.environ.get("QORVEXA_TEST_DATABASE_URL")


def test_liveness_is_ok_without_a_database(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_is_503_when_the_database_is_unreachable(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "database": "unavailable",
        "version": app_version(),
        "schema_versions": [1],
    }


def test_readiness_does_not_log_the_database_url(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    client.get("/api/v1/health")

    unavailable = [r for r in caplog.records if r.getMessage() == "database_unavailable"]
    assert len(unavailable) == 1
    assert "unused@" not in caplog.text
    assert "127.0.0.1" not in caplog.text


@pytest.mark.skipif(TEST_DATABASE_URL is None, reason="QORVEXA_TEST_DATABASE_URL not set")
def test_readiness_is_ok_with_a_reachable_database() -> None:
    app = create_app(Settings(database_url=SecretStr(str(TEST_DATABASE_URL))))

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "ok",
        "version": app_version(),
        "schema_versions": [1],
    }
