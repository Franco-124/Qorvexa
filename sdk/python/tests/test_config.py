"""Configuration resolution: precedence (argument > QORVEXA_* env > default) and validation."""

from typing import Any

import pytest

from qorvexa import ConfigurationError
from qorvexa.config import Settings, resolve_settings


def test_defaults_apply_when_no_argument_or_env() -> None:
    settings = resolve_settings()

    assert settings == Settings(
        api_key=None,
        endpoint="http://localhost:8000",
        enabled=True,
        environment=None,
        capture_content=False,
        flush_interval=5.0,
        batch_size=100,
        max_queue_size=10_000,
        timeout=5.0,
        max_retries=3,
    )


def test_env_overrides_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    env = {
        "QORVEXA_API_KEY": "qvx_env",
        "QORVEXA_ENDPOINT": "https://qorvexa.internal:9000/",
        "QORVEXA_ENABLED": "false",
        "QORVEXA_ENVIRONMENT": "staging",
        "QORVEXA_CAPTURE_CONTENT": "1",
        "QORVEXA_FLUSH_INTERVAL": "2.5",
        "QORVEXA_BATCH_SIZE": "50",
        "QORVEXA_MAX_QUEUE_SIZE": "200",
        "QORVEXA_TIMEOUT": "10",
        "QORVEXA_MAX_RETRIES": "0",
    }
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    settings = resolve_settings()

    assert settings == Settings(
        api_key="qvx_env",
        endpoint="https://qorvexa.internal:9000",
        enabled=False,
        environment="staging",
        capture_content=True,
        flush_interval=2.5,
        batch_size=50,
        max_queue_size=200,
        timeout=10.0,
        max_retries=0,
    )


def test_arguments_override_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_API_KEY", "qvx_env")
    monkeypatch.setenv("QORVEXA_ENABLED", "false")
    monkeypatch.setenv("QORVEXA_BATCH_SIZE", "50")
    monkeypatch.setenv("QORVEXA_CAPTURE_CONTENT", "true")

    settings = resolve_settings(
        api_key="qvx_arg", enabled=True, batch_size=10, capture_content=False
    )

    assert settings.api_key == "qvx_arg"
    assert settings.enabled is True
    assert settings.batch_size == 10
    assert settings.capture_content is False


def test_empty_env_value_counts_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_API_KEY", "")
    monkeypatch.setenv("QORVEXA_BATCH_SIZE", "  ")

    settings = resolve_settings()

    assert settings.api_key is None
    assert settings.batch_size == 100


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("true", True),
        ("TRUE", True),
        ("yes", True),
        ("on", True),
        ("1", True),
        ("false", False),
        ("No", False),
        ("off", False),
        ("0", False),
    ],
)
def test_boolean_env_values(monkeypatch: pytest.MonkeyPatch, raw: str, expected: bool) -> None:
    monkeypatch.setenv("QORVEXA_ENABLED", raw)

    assert resolve_settings().enabled is expected


@pytest.mark.parametrize(
    ("name", "raw"),
    [
        ("QORVEXA_ENABLED", "maybe"),
        ("QORVEXA_BATCH_SIZE", "ten"),
        ("QORVEXA_BATCH_SIZE", "1.5"),
        ("QORVEXA_FLUSH_INTERVAL", "soon"),
        ("QORVEXA_TIMEOUT", "nan"),
        ("QORVEXA_ENDPOINT", "localhost:8000"),
    ],
)
def test_invalid_env_value_raises(monkeypatch: pytest.MonkeyPatch, name: str, raw: str) -> None:
    monkeypatch.setenv(name, raw)

    with pytest.raises(ConfigurationError, match=name):
        resolve_settings()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"batch_size": 0},
        {"batch_size": 501},
        {"batch_size": True},
        {"max_queue_size": 0},
        {"max_retries": -1},
        {"flush_interval": 0},
        {"flush_interval": float("inf")},
        {"timeout": -1.0},
        {"endpoint": "ftp://example.com"},
        {"endpoint": "http://"},
        {"enabled": "yes"},
        {"capture_content": 1},
        {"api_key": 123},
        {"api_key": "qvx_\u2026"},
        {"api_key": "qvx_a\nqvx_b"},
        {"api_key": "Bearer qvx_a"},
        {"environment": ""},
    ],
)
def test_invalid_argument_raises(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ConfigurationError):
        resolve_settings(**kwargs)


def test_batch_size_bounds_are_inclusive() -> None:
    assert resolve_settings(batch_size=1).batch_size == 1
    assert resolve_settings(batch_size=500).batch_size == 500


def test_error_message_never_contains_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QORVEXA_API_KEY", "qvx_secret_value")

    with pytest.raises(ConfigurationError) as excinfo:
        resolve_settings(batch_size=0)

    assert "qvx_secret_value" not in str(excinfo.value)


def test_repr_hides_api_key() -> None:
    settings = resolve_settings(api_key="qvx_secret_value")

    assert "qvx_secret_value" not in repr(settings)
