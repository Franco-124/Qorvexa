"""Building blocks shared by provider adapters: wrapped methods, observers and streams.

Everything here follows the SDK rule that telemetry never breaks the application: failures in
Qorvexa code are logged on the ``qorvexa`` logger, while the provider's own results and
exceptions reach the caller unchanged.
"""

from __future__ import annotations

import functools
import importlib
import logging
import re
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from dataclasses import asdict, dataclass
from types import ModuleType, TracebackType
from typing import Any, Generic, Protocol, TypeVar

from qorvexa.client import Client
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


def load_provider(
    qx: Client, package: str, minimum: tuple[int, int], below_major: int
) -> ModuleType | None:
    """The provider SDK module if ``qx`` records and the installed version is supported.

    Otherwise ``None``: a disabled client is silent, a missing or unsupported package is logged.
    """
    if not qx.enabled:
        return None
    try:
        module = importlib.import_module(package)
    except ImportError:
        logger.warning("Qorvexa cannot instrument %s: the package is not installed", package)
        return None
    version = str(getattr(module, "__version__", ""))
    if not supported_version(version, minimum, below_major):
        logger.warning(
            "Qorvexa: %s %s is not supported (need >=%d.%d,<%d); client not instrumented",
            package,
            version,
            *minimum,
            below_major,
        )
        return None
    return module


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


@dataclass(frozen=True)
class CallSpec:
    """What one instrumented provider method records: span name, provider and observers."""

    name: str
    provider: str
    observers: ObserverFactory
    qx: Client


def wrap_create(resource: Any, spec: CallSpec, is_async: bool) -> None:  # noqa: ANN401
    """Replace ``resource.create`` on this instance only; a second call does nothing."""
    original = resource.create
    if getattr(original, INSTRUMENTED_MARKER, False):
        return
    wrapper = _async_wrapper if is_async else _sync_wrapper
    instrumented = functools.wraps(original)(wrapper(original, spec))
    setattr(instrumented, INSTRUMENTED_MARKER, True)
    resource.create = instrumented


def open_call(spec: CallSpec, kwargs: dict[str, Any]) -> tuple[Span, CallObserver] | None:
    """Open the span and observer of one call, or ``None`` (logged) if telemetry fails."""
    try:
        observer = spec.observers(kwargs)
        span = spec.qx._open_span(spec.name, "llm")
        span.set_llm(spec.provider, requested_model(kwargs))
        return span, observer
    except Exception:  # telemetry must never break the application
        logger.warning("Qorvexa could not start a %s span; continuing without it", spec.provider)
        return None


def _sync_wrapper(original: Callable[..., Any], spec: CallSpec) -> Callable[..., Any]:
    def create(*args: Any, **kwargs: Any) -> Any:  # noqa: ANN401
        opened = open_call(spec, kwargs)
        if opened is None:
            return original(*args, **kwargs)
        span, observer = opened
        try:
            result = original(*args, **kwargs)
        except BaseException as exc:
            end_span(observer, span, exc)
            raise
        if kwargs.get("stream") is True:
            return InstrumentedStream[Any](result, span, observer)
        observe_safely(observer, span, result)
        end_span(observer, span)
        return result

    return create


def _async_wrapper(original: Callable[..., Any], spec: CallSpec) -> Callable[..., Any]:
    async def create(*args: Any, **kwargs: Any) -> Any:  # noqa: ANN401
        opened = open_call(spec, kwargs)
        if opened is None:
            return await original(*args, **kwargs)
        span, observer = opened
        try:
            result = await original(*args, **kwargs)
        except BaseException as exc:
            end_span(observer, span, exc)
            raise
        if kwargs.get("stream") is True:
            return AsyncInstrumentedStream[Any](result, span, observer)
        observe_safely(observer, span, result)
        end_span(observer, span)
        return result

    return create
