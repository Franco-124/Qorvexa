"""``instrument_anthropic``: record Anthropic Messages calls of one client as ``kind="llm"`` spans.

Only the given ``Anthropic`` / ``AsyncAnthropic`` instance is changed; the ``anthropic`` module and
other instances are untouched. Request arguments and responses pass through unchanged
(``docs/SDK_API.md`` §4). Usage is normalized with cache reads and writes counted as input
(``docs/EVENT_SCHEMA.md`` §2.3).
"""

from __future__ import annotations

import functools
import logging
from types import TracebackType
from typing import Any, TypeVar

from qorvexa.client import Client
from qorvexa.providers._common import (
    INSTRUMENTED_MARKER,
    CallObserver,
    CallSpec,
    end_span,
    jsonable,
    load_provider,
    observe_safely,
    open_call,
    record_llm,
    wrap_create,
)
from qorvexa.span import Span
from qorvexa.usage import anthropic_usage

logger = logging.getLogger("qorvexa")

C = TypeVar("C")

PROVIDER = "anthropic"
#: Supported ``anthropic`` package versions: the range the fixture tests run against.
MINIMUM_VERSION = (2, 0)
BELOW_MAJOR = 3
_USAGE_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


def instrument_anthropic(client: C, qx: Client) -> C:
    """Instrument ``client`` (an ``Anthropic`` or ``AsyncAnthropic``) and return it.

    ``messages.create`` and ``messages.stream`` become ``anthropic.messages`` spans, children of
    the current span, streaming included. Nothing happens when ``qx`` is disabled, ``anthropic``
    is not installed or unsupported, or ``client`` is not an Anthropic client; those cases are
    logged, never raised.
    """
    anthropic = load_provider(qx, PROVIDER, MINIMUM_VERSION, BELOW_MAJOR)
    if anthropic is None:
        return client
    if not isinstance(client, (anthropic.Anthropic, anthropic.AsyncAnthropic)):
        logger.warning("Qorvexa: %s is not an Anthropic client; not instrumented", type(client))
        return client
    try:
        is_async = isinstance(client, anthropic.AsyncAnthropic)
        observers = functools.partial(_MessageObserver, capture=qx.settings.capture_content)
        spec = CallSpec("anthropic.messages", PROVIDER, observers, qx)
        wrap_create(client.messages, spec, is_async)
        _wrap_stream(client.messages, spec, anthropic.AnthropicError)
    except Exception:  # telemetry must never break the application
        logger.warning("Qorvexa could not instrument the Anthropic client")
    return client


class _MessageObserver:
    """Reads a Message, or stream events: usage starts in ``message_start``, ends in a delta."""

    def __init__(self, kwargs: dict[str, Any], *, capture: bool) -> None:
        self._capture = capture
        self._input = _message_input(kwargs) if capture else None
        self._usage: dict[str, object] = {}
        self._output: object = None
        self._texts: dict[int, list[str]] = {}

    def observe(self, span: Span, item: object) -> None:
        kind = getattr(item, "type", None)
        if kind == "message":
            self._read_message(span, item)
        elif kind == "message_start":
            self._read_message(span, getattr(item, "message", None))
        elif kind == "message_delta":
            self._merge_usage(span, getattr(item, "usage", None), model=None, finished=True)
        elif kind == "content_block_delta" and self._capture:
            text = getattr(getattr(item, "delta", None), "text", None)
            if isinstance(text, str):
                self._texts.setdefault(getattr(item, "index", 0), []).append(text)

    def finish(self, span: Span) -> None:
        if not self._capture:
            return
        streamed = [
            {"type": "text", "text": "".join(parts)} for _, parts in sorted(self._texts.items())
        ]
        span.set_content(input=self._input, output=self._output or streamed or None)

    def _read_message(self, span: Span, message: object) -> None:
        finished = getattr(message, "stop_reason", None) is not None
        self._merge_usage(
            span, getattr(message, "usage", None), getattr(message, "model", None), finished
        )
        content = getattr(message, "content", None)
        if self._capture and isinstance(content, list) and content:
            self._output = jsonable(content)

    def _merge_usage(self, span: Span, usage: object, model: object, finished: bool) -> None:
        """Later reports override earlier ones field by field; missing fields keep their value.

        Until the message is ``finished`` its output tokens are a placeholder, so they stay unknown.
        """
        reported = {
            name: getattr(usage, name, None)
            for name in _USAGE_FIELDS
            if finished or name != "output_tokens"
        }
        known = {name: value for name, value in reported.items() if value is not None}
        self._usage = {**self._usage, **known}
        record_llm(span, PROVIDER, model, anthropic_usage(self._usage))


def _message_input(kwargs: dict[str, Any]) -> object:
    messages = jsonable(kwargs.get("messages"))
    system = kwargs.get("system")
    if system is None:
        return messages
    return {"system": jsonable(system), "messages": messages}


def _wrap_stream(resource: Any, spec: CallSpec, provider_error: type[Exception]) -> None:  # noqa: ANN401
    """Replace ``resource.stream`` so each stream manager it returns records one span."""
    original = resource.stream
    if getattr(original, INSTRUMENTED_MARKER, False):
        return

    @functools.wraps(original)
    def stream(*args: Any, **kwargs: Any) -> _StreamManager:  # noqa: ANN401
        return _StreamManager(original(*args, **kwargs), spec, kwargs, provider_error)

    setattr(stream, INSTRUMENTED_MARKER, True)
    resource.stream = stream


class _StreamManager:
    """Wraps a (sync or async) ``MessageStreamManager``; the span covers the ``with`` block.

    The span opens when the block is entered, reads ``current_message_snapshot`` (the SDK's
    public accumulated message) when it exits, and is an error only for provider errors.
    """

    def __init__(
        self,
        manager: Any,  # noqa: ANN401
        spec: CallSpec,
        kwargs: dict[str, Any],
        provider_error: type[Exception],
    ) -> None:
        self._manager = manager
        self._spec = spec
        self._kwargs = kwargs
        self._provider_error = provider_error
        self._opened: tuple[Span, CallObserver] | None = None
        self._stream: Any = None

    def __enter__(self) -> Any:  # noqa: ANN401
        self._opened = open_call(self._spec, self._kwargs)
        try:
            self._stream = self._manager.__enter__()
        except BaseException as exc:
            self._end(exc)
            raise
        return self._stream

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            self._manager.__exit__(exc_type, exc, tb)
        finally:
            self._end(exc)

    async def __aenter__(self) -> Any:  # noqa: ANN401
        self._opened = open_call(self._spec, self._kwargs)
        try:
            self._stream = await self._manager.__aenter__()
        except BaseException as exc:
            self._end(exc)
            raise
        return self._stream

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            await self._manager.__aexit__(exc_type, exc, tb)
        finally:
            self._end(exc)

    def __getattr__(self, name: str) -> Any:  # noqa: ANN401
        return getattr(self._manager, name)

    def _end(self, exc: BaseException | None) -> None:
        if self._opened is None:
            return
        span, observer = self._opened
        self._opened = None
        if self._stream is not None:
            observe_safely(observer, span, _snapshot(self._stream))
        end_span(observer, span, exc if isinstance(exc, self._provider_error) else None)


def _snapshot(stream: Any) -> object:  # noqa: ANN401
    """The message accumulated so far, or ``None`` when no event arrived."""
    try:
        return stream.current_message_snapshot
    except Exception:  # the SDK asserts a snapshot exists
        return None
