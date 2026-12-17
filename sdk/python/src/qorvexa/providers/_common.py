"""Building blocks shared by provider adapters: guarded span calls and pass-through streams.

Everything here follows the SDK rule that telemetry never breaks the application: failures in
Qorvexa code are logged on the ``qorvexa`` logger, while the provider's own results and
exceptions reach the caller unchanged.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from dataclasses import asdict
from types import TracebackType
from typing import Any, Generic, Protocol, TypeVar

from qorvexa.span import Span, Usage

logger = logging.getLogger("qorvexa")

T = TypeVar("T")

INSTRUMENTED_MARKER = "__qorvexa_instrumented__"
UNKNOWN_MODEL = "unknown"
MAX_JSON_DEPTH = 32


class CallObserver(Protocol):
    """Reads one provider call: each result or stream item, then ``finish`` before the span ends."""

    def observe(self, span: Span, item: Any) -> None: ...  # noqa: ANN401

    def finish(self, span: Span) -> None: ...


#: Builds the observer of one call from the call's keyword arguments.
ObserverFactory = Callable[[dict[str, Any]], CallObserver]


def supported_version(version: str, minimum: tuple[int, int], below_major: int) -> bool:
    """Whether ``version`` (``"X.Y.Z..."``) is in ``[minimum, below_major.0)``."""
    match = re.match(r"(\d+)\.(\d+)", version)
    if match is None:
        return False
    major_minor = (int(match.group(1)), int(match.group(2)))
    return minimum <= major_minor < (below_major, 0)


def requested_model(kwargs: dict[str, Any]) -> str:
    """The model the caller asked for, used until the provider reports the one it served."""
    model = kwargs.get("model")
    return model if isinstance(model, str) and model else UNKNOWN_MODEL


def observe_safely(observer: CallObserver, span: Span, item: object) -> None:
    """Run ``observer`` on a provider result; log and continue if it fails."""
    try:
        observer.observe(span, item)
    except Exception:  # telemetry must never break the application
        logger.warning("Qorvexa could not read a provider response; usage stays unknown")


def end_span(observer: CallObserver, span: Span, exc: BaseException | None = None) -> None:
    """Let ``observer`` finish (logging any failure), then end ``span`` with ``exc``."""
    try:
        observer.finish(span)
    except Exception:  # telemetry must never break the application
        logger.warning("Qorvexa could not finish reading a provider response")
    span.end(exc)


def jsonable(value: object, depth: int = 0) -> object:
    """A JSON-ready copy of request or response content; never iterates caller iterables.

    Provider objects are dumped with ``model_dump``; lists, tuples and mappings are copied; any
    other value (generators, files, bytes) becomes a ``"<type>"`` placeholder.
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if depth >= MAX_JSON_DEPTH:
        return "<truncated>"
    if isinstance(value, Mapping):
        return {str(key): jsonable(item, depth + 1) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item, depth + 1) for item in value]
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        return jsonable(dump(mode="json", exclude_none=True), depth + 1)
    return f"<{type(value).__name__}>"


def record_llm(span: Span, provider: str, model: object, usage: Usage | None) -> None:
    """Set the reported model (when present) and normalized usage (when reported)."""
    if isinstance(model, str) and model:
        span.set_llm(provider, model)
    if usage is not None:
        span.set_usage(**asdict(usage))


class InstrumentedStream(Generic[T]):
    """Pass-through iterator over a provider stream; ends the span when exhausted or closed.

    Unknown attributes (``response``, ``until_done()`` ...) are forwarded to the wrapped stream.
    """

    def __init__(self, stream: Any, span: Span, observer: CallObserver) -> None:  # noqa: ANN401
        self._stream = stream
        self._span = span
        self._observer = observer

    def __iter__(self) -> Iterator[T]:
        return self

    def __next__(self) -> T:
        try:
            item: T = next(self._stream)
        except StopIteration:
            end_span(self._observer, self._span)
            raise
        except BaseException as exc:
            end_span(self._observer, self._span, exc)
            raise
        observe_safely(self._observer, self._span, item)
        return item

    def __enter__(self) -> InstrumentedStream[T]:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        try:
            self._stream.close()
        finally:
            end_span(self._observer, self._span)

    def __getattr__(self, name: str) -> Any:  # noqa: ANN401
        return getattr(self._stream, name)


class AsyncInstrumentedStream(Generic[T]):
    """Async counterpart of :class:`InstrumentedStream`."""

    def __init__(self, stream: Any, span: Span, observer: CallObserver) -> None:  # noqa: ANN401
        self._stream = stream
        self._span = span
        self._observer = observer

    def __aiter__(self) -> AsyncIterator[T]:
        return self

    async def __anext__(self) -> T:
        try:
            item: T = await self._stream.__anext__()
        except StopAsyncIteration:
            end_span(self._observer, self._span)
            raise
        except BaseException as exc:
            end_span(self._observer, self._span, exc)
            raise
        observe_safely(self._observer, self._span, item)
        return item

    async def __aenter__(self) -> AsyncInstrumentedStream[T]:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.close()

    async def close(self) -> None:
        try:
            await self._stream.close()
        finally:
            end_span(self._observer, self._span)

    def __getattr__(self, name: str) -> Any:  # noqa: ANN401
        return getattr(self._stream, name)
