"""Client construction and lifecycle."""

import logging
import socket
import threading

import pytest

from conftest import FakeIngest
from qorvexa import Client, ConfigurationError


def test_client_exposes_resolved_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_ENVIRONMENT", "production")

    client = Client(api_key="qvx_test", endpoint="http://qorvexa:8000", batch_size=20)

    assert client.settings.endpoint == "http://qorvexa:8000"
    assert client.settings.environment == "production"
    assert client.settings.batch_size == 20
    assert client.enabled is True


def test_invalid_configuration_raises_at_construction() -> None:
    with pytest.raises(ConfigurationError):
        Client(api_key="qvx_test", batch_size=0)


def test_missing_api_key_warns_once_and_disables(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        client = Client()

    assert client.enabled is False
    warnings = [r for r in caplog.records if r.name == "qorvexa" and r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "QORVEXA_API_KEY" in warnings[0].getMessage()


def test_api_key_from_env_enables_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_API_KEY", "qvx_env")

    assert Client().enabled is True


def test_disabled_client_without_api_key_does_not_warn(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="qorvexa"):
        client = Client(enabled=False)

    assert client.enabled is False
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_disabled_client_is_a_no_op() -> None:
    threads_before = threading.active_count()

    client = Client(api_key="qvx_test", enabled=False)

    assert threading.active_count() == threads_before
    assert client.flush() is True
    client.close()
    assert threading.active_count() == threads_before


def test_close_is_idempotent_and_flush_after_close_returns_true() -> None:
    client = Client(api_key="qvx_test")

    client.close()
    client.close()

    assert client.flush(timeout=0.1) is True


def test_repr_never_contains_api_key() -> None:
    client = Client(api_key="qvx_secret_value")

    assert "qvx_secret_value" not in repr(client)


def test_spans_and_events_reach_the_ingest_api_on_flush(fake_ingest: FakeIngest) -> None:
    client = Client(api_key="qvx_test", endpoint=fake_ingest.url)

    with client.trace("run"), client.span("lookup", kind="tool"):
        client.capture("cache.miss")

    assert client.flush(timeout=5) is True
    headers, body = fake_ingest.requests[0]
    assert headers["Authorization"] == "Bearer qvx_test"
    assert body["schema_version"] == 1
    assert [(r["event_type"], r["name"]) for r in fake_ingest.records()] == [
        ("event", "cache.miss"),
        ("span", "lookup"),
        ("span", "run"),
    ]
    client.close()


def test_close_delivers_records_still_queued(fake_ingest: FakeIngest) -> None:
    client = Client(api_key="qvx_test", endpoint=fake_ingest.url, flush_interval=60)

    with client.trace("run"):
        pass
    client.close(timeout=5)

    assert [r["name"] for r in fake_ingest.records()] == ["run"]


def test_backend_down_never_raises_into_the_application() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    client = Client(api_key="qvx_test", endpoint=f"http://127.0.0.1:{port}", timeout=0.5)

    with client.trace("run"):
        pass

    assert client.flush(timeout=5) is True
    client.close()
