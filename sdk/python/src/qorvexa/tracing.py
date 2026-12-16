"""Opening spans: :func:`start_span` and :class:`SpanScope`, the object behind ``client.span()``.

A :class:`SpanScope` works as a sync or async context manager and as a decorator for sync and
async functions (``docs/SDK_API.md`` §3.2). Exceptions from user code mark the span as failed and
propagate unchanged; failures inside the SDK are logged and never reach user code.
"""

from __future__ import annotations

import contextvars
import functools
import inspect
import logging
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass
from types import TracebackType
from typing import Any, ParamSpec, TypeVar, overload

from qorvexa.context import SpanContext, attach, current_context, detach
from qorvexa.ids import new_span_id, new_trace_id, parse_traceparent
from qorvexa.span import SPAN_KINDS, Span, SpanData

logger = logging.getLogger("qorvexa")

P = ParamSpec("P")
R = TypeVar("R")


@dataclass(frozen=True)
class SpanOptions:
    """Everything needed to open one span; ``kind="trace"`` starts a new trace."""

    name: str
    kind: str
    agent: str | None = None
    workflow: str | None = None
    metadata: Mapping[str, object] | None = None
    traceparent: str | None = None


@dataclass(frozen=True)
class Recorder:
    """Where spans of one client go. ``recording=False`` makes every span a detached no-op."""

    recording: bool
    capture_content: bool
    on_end: Callable[[SpanData], None]


def start_span(options: SpanOptions, recorder: Recorder) -> Span:
    """Create a span parented to the active context (or to ``traceparent`` for a new trace)."""
    parent = None if options.kind == "trace" else current_context()
    span_id = new_span_id()
    if parent is not None:
        context = parent.child(span_id, agent=options.agent, workflow=options.workflow)
        parent_span_id: str | None = parent.span_id
    else:
        remote = parse_traceparent(options.traceparent) if options.traceparent else None
        if options.traceparent and remote is None:
            logger.debug("Qorvexa ignored an invalid traceparent; starting a new trace")
        trace_id = remote.trace_id if remote else new_trace_id()
        parent_span_id = remote.span_id if remote else None
        context = SpanContext(trace_id, span_id, options.agent, options.workflow)
    return Span(
        context,
        name=options.name,
        kind=options.kind,
        parent_span_id=parent_span_id,
        metadata=options.metadata,
        capture_content=recorder.capture_content,
        on_end=recorder.on_end if recorder.recording else None,
    )


def checked_kind(kind: str) -> str:
    """``kind`` if a user may choose it, otherwise ``custom`` with a warning."""
    if kind in SPAN_KINDS:
        return kind
    logger.warning("Qorvexa span kind %r is not supported; using 'custom'", kind)
    return "custom"


class SpanScope:
    """Runs a block or a function inside a new span. One ``with`` per instance."""

    def __init__(self, options: SpanOptions, recorder: Recorder) -> None:
        self._options = options
        self._recorder = recorder
        self._open: list[tuple[Span, contextvars.Token[SpanContext | None] | None]] = []

    def __enter__(self) -> Span:
        span = self._start()
        token = None
        if self._recorder.recording:
            token = attach(span.context)
        self._open.append((span, token))
        return span

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if not self._open:  # exit without a matching enter: nothing to close
            return
        span, token = self._open.pop()
        if token is not None:
            detach(token)
        span.end(exc)

    async def __aenter__(self) -> Span:
        return self.__enter__()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.__exit__(exc_type, exc, tb)

    @overload
    def __call__(
        self, fn: Callable[P, Coroutine[Any, Any, R]]
    ) -> Callable[P, Coroutine[Any, Any, R]]: ...

    @overload
    def __call__(self, fn: Callable[P, R]) -> Callable[P, R]: ...

    def __call__(self, fn: Callable[P, Any]) -> Callable[P, Any]:
        """Decorate ``fn`` so each call runs in its own new span."""
        if inspect.iscoroutinefunction(fn):

            @functools.wraps(fn)
            async def async_wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:  # noqa: ANN401
                async with SpanScope(self._options, self._recorder):
                    return await fn(*args, **kwargs)

            return async_wrapper

        @functools.wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:  # noqa: ANN401
            with SpanScope(self._options, self._recorder):
                return fn(*args, **kwargs)

        return wrapper

    def _start(self) -> Span:
        try:
            return start_span(self._options, self._recorder)
        except Exception:  # telemetry must never break the application
            logger.warning("Qorvexa could not start span; continuing without it")
            detached = SpanContext(new_trace_id(), new_span_id())
            return Span(detached, name=self._options.name, kind=self._options.kind)
