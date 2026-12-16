"""Client construction and lifecycle."""

import logging
import threading

import pytest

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
