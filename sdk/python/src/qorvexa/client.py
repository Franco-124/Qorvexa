"""The :class:`Client`: configuration and lifecycle.

The background transport (ADR 0009) is added in work unit P1-6; until then ``flush()`` and
``close()`` have nothing to send and return immediately.
"""

from __future__ import annotations

import logging

from qorvexa.config import Settings, resolve_settings

logger = logging.getLogger("qorvexa")


class Client:
    """Entry point of the SDK. Create one per process and reuse it.

    Explicit arguments override ``QORVEXA_*`` environment variables, which override defaults
    (see ``docs/SDK_API.md`` §2). Invalid configuration raises
    :class:`qorvexa.ConfigurationError` here, at construction. With ``enabled=False``, or with no
    API key, every method is a no-op and no thread is started.
    """

    def __init__(
        self,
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
    ) -> None:
        self._settings = resolve_settings(
            api_key,
            endpoint,
            enabled=enabled,
            environment=environment,
            capture_content=capture_content,
            flush_interval=flush_interval,
            batch_size=batch_size,
            max_queue_size=max_queue_size,
            timeout=timeout,
            max_retries=max_retries,
        )
        self._enabled = self._settings.enabled and self._settings.api_key is not None
        if self._settings.enabled and not self._enabled:
            logger.warning(
                "Qorvexa telemetry is disabled: no API key. "
                "Pass api_key to Client() or set QORVEXA_API_KEY."
            )

    @property
    def settings(self) -> Settings:
        """The resolved, validated settings."""
        return self._settings

    @property
    def enabled(self) -> bool:
        """Whether telemetry is recorded and sent (``False`` when disabled or without API key)."""
        return self._enabled

    def flush(self, timeout: float = 5.0) -> bool:
        """Block until queued records are sent; return ``False`` if ``timeout`` expires first."""
        return True

    def close(self, timeout: float = 5.0) -> None:
        """Flush and stop the background worker. Safe to call more than once."""

    def __repr__(self) -> str:
        return f"Client(endpoint={self._settings.endpoint!r}, enabled={self._enabled})"
