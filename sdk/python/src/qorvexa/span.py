"""The :class:`Span` handle and the immutable :class:`SpanData` it emits when it ends.

A ``Span`` is the object user code receives from ``client.trace()`` / ``client.span()``
(``docs/SDK_API.md`` §3.3). It collects attributes while the span is open; :meth:`Span.end`
freezes them into one :class:`SpanData`, which the client serializes and sends (P1-5, P1-6).
Misuse never raises: invalid values are logged on the ``qorvexa`` logger and ignored.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from types import MappingProxyType
from typing import Literal

from qorvexa.context import SpanContext
from qorvexa.ids import format_traceparent, new_event_id

logger = logging.getLogger("qorvexa")

MetadataValue = str | int | float | bool | None
SpanStatus = Literal["success", "error"]

#: Kinds a user may pass to ``client.span()``; ``trace`` is reserved for ``client.trace()``.
SPAN_KINDS = frozenset({"agent", "workflow", "llm", "tool", "retrieval", "custom"})
MAX_ERROR_TYPE_CHARS = 128
MAX_ERROR_MESSAGE_CHARS = 2048
MAX_METADATA_KEY_CHARS = 64


@dataclass(frozen=True)
class SpanError:
    type: str
    message: str | None = None


@dataclass(frozen=True)
class Usage:
    """Normalized token usage (EVENT_SCHEMA §2.2). ``None`` means unknown, never zero."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    cache_write_input_tokens: int | None = None
    reasoning_tokens: int | None = None


@dataclass(frozen=True)
class ReportedCost:
    amount: Decimal
    currency: str = "USD"


@dataclass(frozen=True)
class LlmInfo:
    provider: str
    model: str
    usage: Usage | None = None
    reported_cost: ReportedCost | None = None


@dataclass(frozen=True)
class Content:
    input: object = None
    output: object = None


@dataclass(frozen=True)
class SpanData:
    """A finished span, ready to serialize. Times are Unix nanoseconds and a monotonic duration."""

    event_id: str
    trace_id: str
    span_id: str
    parent_span_id: str | None
    kind: str
    name: str
    start_time_ns: int
    duration_ns: int
    status: SpanStatus
    error: SpanError | None
    agent: str | None
    workflow: str | None
    llm: LlmInfo | None
    metadata: Mapping[str, MetadataValue]
    content: Content | None


class Span:
    """Handle to an open span. Obtain it from ``client.trace()`` or ``client.span()``."""

    def __init__(
        self,
        context: SpanContext,
        *,
        name: str,
        kind: str,
        parent_span_id: str | None = None,
        metadata: Mapping[str, object] | None = None,
        capture_content: bool = False,
        on_end: Callable[[SpanData], None] | None = None,
    ) -> None:
        self._context = context
        self._name = name
        self._kind = kind
        self._parent_span_id = parent_span_id
        self._capture_content = capture_content
        self._on_end = on_end
        self._start_time_ns = time.time_ns()
        self._start_perf_ns = time.perf_counter_ns()
        self._metadata: dict[str, MetadataValue] = {}
        self._error: SpanError | None = None
        self._llm: tuple[str, str] | None = None
        self._usage: Usage | None = None
        self._reported_cost: ReportedCost | None = None
        self._content: Content | None = None
        self._ended = False
        self.set_metadata(**{str(key): value for key, value in (metadata or {}).items()})

    @property
    def trace_id(self) -> str:
        return self._context.trace_id

    @property
    def span_id(self) -> str:
        return self._context.span_id

    @property
    def context(self) -> SpanContext:
        """The context children of this span inherit."""
        return self._context

    def traceparent(self) -> str:
        """W3C ``traceparent`` value to continue this trace in another process or service."""
        return format_traceparent(self.trace_id, self.span_id)

    def set_metadata(self, **values: object) -> None:
        """Add metadata; values must be strings, numbers, booleans or ``None``."""
        if self._writable("set_metadata"):
            self._metadata.update(valid_metadata(values))

    def set_llm(self, provider: str, model: str) -> None:
        """Record the provider and the model it reported. Only for ``kind="llm"``."""
        if self._writable("set_llm", llm_only=True):
            self._llm = (provider.lower(), model)

    def set_usage(
        self,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        cached_input_tokens: int | None = None,
        cache_write_input_tokens: int | None = None,
        reasoning_tokens: int | None = None,
    ) -> None:
        """Record normalized usage. Only for ``kind="llm"``; unknown values stay ``None``."""
        if not self._writable("set_usage", llm_only=True):
            return
        usage = Usage(
            input_tokens,
            output_tokens,
            cached_input_tokens,
            cache_write_input_tokens,
            reasoning_tokens,
        )
        if all(_is_token_count(value) for value in vars(usage).values()):
            self._usage = usage
        else:
            logger.warning("Qorvexa usage ignored: token counts must be integers >= 0 or None")

    def set_reported_cost(self, amount: Decimal | str | float, currency: str = "USD") -> None:
        """Record a cost reported by the provider itself. Only for ``kind="llm"``."""
        if not self._writable("set_reported_cost", llm_only=True):
            return
        try:
            value = Decimal(str(amount))
        except (InvalidOperation, ValueError):
            value = Decimal("NaN")
        if value.is_finite() and value >= 0:
            self._reported_cost = ReportedCost(value, currency)
        else:
            logger.warning("Qorvexa reported cost ignored: amount must be a number >= 0")

    def set_content(self, input: object = None, output: object = None) -> None:
        """Attach prompts and outputs; ignored unless the client has ``capture_content=True``."""
        if self._capture_content and self._writable("set_content"):
            self._content = Content(input, output)

    def set_error(
        self, exc_or_type: BaseException | type[BaseException] | str, message: str | None = None
    ) -> None:
        """Mark the span as failed without raising."""
        if not self._writable("set_error"):
            return
        if isinstance(exc_or_type, BaseException):
            type_name = type(exc_or_type).__qualname__
            message = str(exc_or_type) if message is None else message
        elif isinstance(exc_or_type, type):
            type_name = exc_or_type.__qualname__
        else:
            type_name = str(exc_or_type).strip() or "Error"
        self._error = SpanError(
            type_name[:MAX_ERROR_TYPE_CHARS],
            None if message is None else message[:MAX_ERROR_MESSAGE_CHARS],
        )

    def end(self, exc: BaseException | None = None) -> None:
        """Finish the span once, recording ``exc`` as its error. Later calls do nothing."""
        if self._ended:
            return
        if exc is not None:
            self.set_error(exc)
        self._ended = True
        if self._on_end is None:
            return
        try:
            self._on_end(self._freeze(time.perf_counter_ns() - self._start_perf_ns))
        except Exception:  # telemetry must never break the application
            logger.warning("Qorvexa could not record a finished span")

    def _freeze(self, duration_ns: int) -> SpanData:
        kind, llm = self._kind, None
        if self._llm is not None:
            llm = LlmInfo(*self._llm, usage=self._usage, reported_cost=self._reported_cost)
        elif kind == "llm":  # the wire format requires provider and model for llm spans
            logger.warning(
                "Qorvexa llm span %r sent as kind='custom': set_llm() was not called", self._name
            )
            kind = "custom"
        return SpanData(
            event_id=new_event_id(),
            trace_id=self.trace_id,
            span_id=self.span_id,
            parent_span_id=self._parent_span_id,
            kind=kind,
            name=self._name,
            start_time_ns=self._start_time_ns,
            duration_ns=max(duration_ns, 0),
            status="error" if self._error is not None else "success",
            error=self._error,
            agent=self._context.agent,
            workflow=self._context.workflow,
            llm=llm,
            metadata=MappingProxyType(dict(self._metadata)),
            content=self._content,
        )

    def _writable(self, method: str, *, llm_only: bool = False) -> bool:
        if self._ended:
            logger.debug("Qorvexa %s ignored: span already ended", method)
            return False
        if llm_only and self._kind != "llm":
            logger.warning("Qorvexa %s ignored: only valid for kind='llm' spans", method)
            return False
        return True

    def __repr__(self) -> str:
        return f"Span(name={self._name!r}, kind={self._kind!r}, span_id={self.span_id!r})"


def valid_metadata(values: Mapping[str, object]) -> dict[str, MetadataValue]:
    """The entries of ``values`` allowed as metadata or event attributes; others are logged."""
    accepted: dict[str, MetadataValue] = {}
    for key, value in values.items():
        if not 1 <= len(key) <= MAX_METADATA_KEY_CHARS:
            logger.warning("Qorvexa metadata key ignored: length must be 1-64 characters")
        elif value is not None and not isinstance(value, (str, int, float, bool)):
            logger.warning(
                "Qorvexa metadata %r ignored: unsupported type %s", key, type(value).__name__
            )
        else:
            accepted[key] = value
    return accepted


def _is_token_count(value: object) -> bool:
    return value is None or (isinstance(value, int) and not isinstance(value, bool) and value >= 0)
