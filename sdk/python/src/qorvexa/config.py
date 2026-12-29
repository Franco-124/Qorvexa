"""SDK settings resolved from arguments and ``QORVEXA_*`` environment variables.

Precedence per setting: explicit argument, then environment variable, then default. An argument
of ``None`` means "not given". Empty or blank environment values count as unset.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar
from urllib.parse import urlsplit

from qorvexa.errors import ConfigurationError

_ENV_PREFIX = "QORVEXA_"
_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})
MAX_BATCH_SIZE = 500

T = TypeVar("T")
Parser = Callable[[str, str], T]
Checker = Callable[[object, str], T]


@dataclass(frozen=True)
class Settings:
    """Validated, immutable client settings."""

    api_key: str | None = field(repr=False)
    endpoint: str
    enabled: bool
    environment: str | None
    capture_content: bool
    flush_interval: float
    batch_size: int
    max_queue_size: int
    timeout: float
    max_retries: int


def resolve_settings(
    api_key: str | None = None,
    endpoint: str | None = None,
    *,
    enabled: bool | None = None,
    environment: str | None = None,
    capture_content: bool | None = None,
    flush_interval: float | None = None,
    batch_size: int | None = None,
    max_queue_size: int | None = None,
    timeout: float | None = None,
    max_retries: int | None = None,
) -> Settings:
    """Resolve and validate settings; raise :class:`ConfigurationError` on invalid input."""
    return Settings(
        api_key=_resolve("api_key", api_key, None, _parse_text, _check_api_key),
        endpoint=_resolve(
            "endpoint", endpoint, "http://localhost:8000", _parse_text, _check_endpoint
        ),
        enabled=_resolve("enabled", enabled, True, _parse_bool, _check_bool),
        environment=_resolve("environment", environment, None, _parse_text, _check_text),
        capture_content=_resolve(
            "capture_content", capture_content, False, _parse_bool, _check_bool
        ),
        flush_interval=_resolve(
            "flush_interval", flush_interval, 5.0, _parse_float, _check_positive_float
        ),
        batch_size=_resolve("batch_size", batch_size, 100, _parse_int, _int_in(1, MAX_BATCH_SIZE)),
        max_queue_size=_resolve("max_queue_size", max_queue_size, 10_000, _parse_int, _int_in(1)),
        timeout=_resolve("timeout", timeout, 5.0, _parse_float, _check_positive_float),
        max_retries=_resolve("max_retries", max_retries, 3, _parse_int, _int_in(0)),
    )


def _resolve(
    name: str, argument: object, default: T, parse: Parser[object], check: Checker[T]
) -> T:
    if argument is not None:
        return check(argument, name)
    env_name = _ENV_PREFIX + name.upper()
    raw = os.environ.get(env_name, "").strip()
    if not raw:
        return default
    return check(parse(raw, env_name), env_name)


def _parse_text(raw: str, label: str) -> object:
    return raw


def _parse_bool(raw: str, label: str) -> object:
    lowered = raw.lower()
    if lowered in _TRUE_VALUES:
        return True
    if lowered in _FALSE_VALUES:
        return False
    raise ConfigurationError(f"{label} must be one of: true, false, 1, 0, yes, no, on, off")


def _parse_int(raw: str, label: str) -> object:
    try:
        return int(raw)
    except ValueError:
        raise ConfigurationError(f"{label} must be an integer") from None


def _parse_float(raw: str, label: str) -> object:
    try:
        return float(raw)
    except ValueError:
        raise ConfigurationError(f"{label} must be a number") from None


def _check_text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{label} must be a non-empty string")
    return value.strip()


def _check_api_key(value: object, label: str) -> str:
    text = _check_text(value, label)
    if not text.isascii() or not text.isprintable() or " " in text:
        # It could never be sent as a header. The message must not repeat the value.
        raise ConfigurationError(
            f"{label} must be the API key alone: ASCII, on one line and without spaces"
        )
    return text


def _check_bool(value: object, label: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigurationError(f"{label} must be a boolean")
    return value


def _check_positive_float(value: object, label: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ConfigurationError(f"{label} must be a finite number greater than 0")
    return float(value)


def _int_in(minimum: int, maximum: int | None = None) -> Checker[int]:
    bounds = f"between {minimum} and {maximum}" if maximum is not None else f">= {minimum}"

    def check(value: object, label: str) -> int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise ConfigurationError(f"{label} must be an integer {bounds}")
        if value < minimum or (maximum is not None and value > maximum):
            raise ConfigurationError(f"{label} must be an integer {bounds}")
        return value

    return check


def _check_endpoint(value: object, label: str) -> str:
    text = _check_text(value, label)
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConfigurationError(f"{label} must be an http:// or https:// URL with a host")
    return text.rstrip("/")
