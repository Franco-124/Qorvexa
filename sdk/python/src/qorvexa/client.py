"""The :class:`Client`: configuration, tracing entry points and delivery lifecycle."""

from __future__ import annotations

import functools
import logging
import time
from collections.abc import Mapping

from qorvexa.config import Settings, resolve_settings
from qorvexa.context import current_context
from qorvexa.records import Record, event_record, span_record
from qorvexa.retry import RetryPolicy
from qorvexa.sender import HttpSender
from qorvexa.span import Span, SpanData, valid_metadata
from qorvexa.stats import ClientStats
from qorvexa.tracing import (
    Recorder,
    SpanOptions,
    SpanScope,
    checked_kind,
    current_span,
    start_span,
)
from qorvexa.transport import Transport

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
        self._recorder = Recorder(
            recording=self._enabled,
            capture_content=self._settings.capture_content,
            on_end=self._on_span_end,
        )
        self._transport = self._start_transport() if self._enabled else None

    @property
    def settings(self) -> Settings:
        """The resolved, validated settings."""
        return self._settings

    @property
    def enabled(self) -> bool:
        """Whether telemetry is recorded and sent (``False`` when disabled or without API key)."""
        return self._enabled

    def trace(
        self,
        name: str,
        *,
        agent: str | None = None,
        workflow: str | None = None,
        metadata: Mapping[str, object] | None = None,
        traceparent: str | None = None,
    ) -> SpanScope:
        """Start a new trace (root span, ``kind="trace"``), even inside another trace.

        ``agent`` and ``workflow`` are inherited by every child span. Pass a W3C ``traceparent``
        from another process to continue its trace instead of starting a new one.
        """
        options = SpanOptions(name, "trace", agent, workflow, metadata, traceparent)
        return SpanScope(options, self._recorder)

    def span(
        self,
        name: str,
        kind: str = "custom",
        *,
        agent: str | None = None,
        workflow: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> SpanScope:
        """Start a child of the current span; a context manager (sync or async) or a decorator.

        ``kind`` is one of ``agent``, ``workflow``, ``llm``, ``tool``, ``retrieval``, ``custom``.
        With no active trace, the span starts a new trace and becomes its root.
        """
        options = SpanOptions(name, checked_kind(kind), agent, workflow, metadata)
        return SpanScope(options, self._recorder)

    def capture(self, name: str, attributes: Mapping[str, object] | None = None) -> None:
        """Record a point-in-time event in the current span; dropped outside any trace."""
        if not self._enabled:
            return
        try:
            context = current_context()
            if context is None:
                logger.debug("Qorvexa capture %r dropped: no active trace", name)
                return
            record = event_record(
                name=name,
                trace_id=context.trace_id,
                span_id=context.span_id,
                timestamp_ns=time.time_ns(),
                attributes=valid_metadata(attributes or {}),
            )
            self._emit(record)
        except Exception:  # telemetry must never break the application
            logger.warning("Qorvexa could not record a captured event")

    def current_span(self) -> Span | None:
        """The active span in this context, or ``None`` outside any trace or when disabled."""
        return current_span()

    def _open_span(self, name: str, kind: str) -> Span:
        """Open a span that is not made current: the leaf span of an instrumented provider call."""
        return start_span(SpanOptions(name, kind), self._recorder)

    def _start_transport(self) -> Transport | None:
        """Build the background delivery pipeline; overridden by in-memory test clients."""
        api_key = self._settings.api_key
        return None if api_key is None else _transport(self._settings, api_key)

    def _on_span_end(self, data: SpanData) -> None:
        """Receive each finished span and emit it as a wire record. Errors are logged by Span."""
        self._emit(span_record(data, environment=self._settings.environment))

    def _emit(self, record: Record) -> None:
        """Hand one wire record to the background transport without blocking."""
        if self._transport is not None:
            self._transport.enqueue(record)

    def flush(self, timeout: float = 5.0) -> bool:
        """Block until queued records are sent; return ``False`` if ``timeout`` expires first."""
        if self._transport is None:
            return True
        try:
            return self._transport.flush(timeout)
        except Exception:  # telemetry must never break the application
            logger.warning("Qorvexa flush failed")
            return False

    def close(self, timeout: float = 5.0) -> None:
        """Flush and stop the background worker. Safe to call more than once.

        Also runs at interpreter exit. Records sent after ``close()`` are dropped.
        """
        if self._transport is None:
            return
        try:
            self._transport.close(timeout)
        except Exception:  # telemetry must never break the application
            logger.warning("Qorvexa close failed")

    def stats(self) -> ClientStats:
        """Delivery counters: queued, sent, dropped (queue full or after retries) and rejected."""
        if self._transport is None:
            return ClientStats()
        return self._transport.stats()

    def __repr__(self) -> str:
        return f"Client(endpoint={self._settings.endpoint!r}, enabled={self._enabled})"


def _transport(settings: Settings, api_key: str) -> Transport:
    sender_factory = functools.partial(
        HttpSender,
        endpoint=settings.endpoint,
        api_key=api_key,
        timeout=settings.timeout,
    )
    return Transport(
        sender_factory,
        batch_size=settings.batch_size,
        flush_interval=settings.flush_interval,
        max_queue_size=settings.max_queue_size,
        retry=RetryPolicy(max_retries=settings.max_retries),
    )
