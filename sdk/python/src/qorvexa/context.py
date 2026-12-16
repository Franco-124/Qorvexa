"""The active span, held in a :class:`contextvars.ContextVar`.

``contextvars`` makes nesting follow ``await``, ``asyncio.gather`` and ``asyncio.create_task``
automatically. Threads start with an empty context, so work handed to a thread keeps its parent
only when wrapped with :func:`wrap_context` (``docs/SDK_API.md`` §6).
"""

from __future__ import annotations

import contextvars
import functools
import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import ParamSpec, TypeVar

logger = logging.getLogger("qorvexa")

P = ParamSpec("P")
R = TypeVar("R")
T = TypeVar("T")


@dataclass(frozen=True)
class SpanContext:
    """Immutable identity of the active span plus the attribution its children inherit."""

    trace_id: str
    span_id: str
    agent: str | None = None
    workflow: str | None = None

    def child(
        self, span_id: str, *, agent: str | None = None, workflow: str | None = None
    ) -> SpanContext:
        """Context for a child span: same trace, inherited ``agent``/``workflow`` unless given."""
        return replace(
            self,
            span_id=span_id,
            agent=agent if agent is not None else self.agent,
            workflow=workflow if workflow is not None else self.workflow,
        )


_current: contextvars.ContextVar[SpanContext | None] = contextvars.ContextVar(
    "qorvexa_span_context", default=None
)


def current_context() -> SpanContext | None:
    """The active span's context, or ``None`` outside any trace."""
    return _current.get()


def attach(ctx: SpanContext) -> contextvars.Token[SpanContext | None]:
    """Make ``ctx`` the active context; pass the returned token to :func:`detach`."""
    return _current.set(ctx)


def detach(token: contextvars.Token[SpanContext | None]) -> None:
    """Restore the context active before :func:`attach`. Never raises."""
    reset_quietly(_current, token)


def reset_quietly(var: contextvars.ContextVar[T], token: contextvars.Token[T]) -> None:
    """Reset ``var`` to its value before ``token`` was issued. Never raises.

    A token from another context (for example a span ended in a different task than it started)
    cannot be reset; it is logged and ignored so telemetry never breaks the application.
    """
    try:
        var.reset(token)
    except (ValueError, RuntimeError):
        logger.debug("Qorvexa context token belongs to another context; ignored", exc_info=True)


def wrap_context(fn: Callable[P, R]) -> Callable[P, R]:
    """Bind ``fn`` to the caller's current context so it keeps the parent span in a thread.

    Usage: ``executor.submit(qorvexa.wrap_context(fn), *args)``. The context is captured now; each
    call runs in its own copy of it, so one wrapped callable may run concurrently (for example
    with ``executor.map``) and changes made by one call never leak into another.
    """
    captured = contextvars.copy_context()

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return captured.copy().run(fn, *args, **kwargs)

    return wrapper
