"""Building blocks shared by provider adapters: guarded span calls and pass-through streams.

Everything here follows the SDK rule that telemetry never breaks the application: failures in
Qorvexa code are logged on the ``qorvexa`` logger, while the provider's own results and
exceptions reach the caller unchanged.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import asdict
from types import TracebackType
from typing import Any, Generic, TypeVar

from qorvexa.span import Span, Usage

logger = logging.getLogger("qorvexa")

T = TypeVar("T")
Observer = Callable[[Span, Any], None]

INSTRUMENTED_MARKER = "__qorvexa_instrumented__"
UNKNOWN_MODEL = "unknown"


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


def observe_safely(observer: Observer, span: Span, item: object) -> None:
    """Run ``observer`` on a provider result; log and continue if it fails."""
    try:
        observer(span, item)
    except Exception:  # telemetry must never break the application
        logger.warning("Qorvexa could not read a provider response; usage stays unknown")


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

    def __init__(self, stream: Any, span: Span, observer: Observer) -> None:  # noqa: ANN401
        self._stream = stream
        self._span = span
        self._observer = observer

    def __iter__(self) -> Iterator[T]:
        return self

    def __next__(self) -> T:
        try:
            item: T = next(self._stream)
        except StopIteration:
            self._span.end()
            raise
        except BaseException as exc:
            self._span.end(exc)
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
            self._span.end()

    def __getattr__(self, name: str) -> Any:  # noqa: ANN401
        return getattr(self._stream, name)


class AsyncInstrumentedStream(Generic[T]):
    """Async counterpart of :class:`InstrumentedStream`."""

    def __init__(self, stream: Any, span: Span, observer: Observer) -> None:  # noqa: ANN401
        self._stream = stream
        self._span = span
        self._observer = observer

    def __aiter__(self) -> AsyncIterator[T]:
        return self

    async def __anext__(self) -> T:
        try:
            item: T = await self._stream.__anext__()
        except StopAsyncIteration:
            self._span.end()
            raise
        except BaseException as exc:
            self._span.end(exc)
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
            self._span.end()

    def __getattr__(self, name: str) -> Any:  # noqa: ANN401
        return getattr(self._stream, name)
