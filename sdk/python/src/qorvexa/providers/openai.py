"""``instrument_openai``: record OpenAI calls of one client instance as ``kind="llm"`` spans.

Only the given ``OpenAI`` / ``AsyncOpenAI`` instance is changed, by replacing ``create`` on its
own resource objects; the ``openai`` module and other instances are untouched. Request arguments
and responses pass through unchanged (``docs/SDK_API.md`` §4, ``docs/ARCHITECTURE.md`` §4.1).
"""

from __future__ import annotations

import functools
import logging
from collections.abc import Callable
from typing import Any, TypeVar

from qorvexa.client import Client
from qorvexa.providers._common import (
    INSTRUMENTED_MARKER,
    AsyncInstrumentedStream,
    InstrumentedStream,
    Observer,
    observe_safely,
    record_llm,
    requested_model,
    supported_version,
)
from qorvexa.span import Span
from qorvexa.usage import openai_usage

logger = logging.getLogger("qorvexa")

C = TypeVar("C")

PROVIDER = "openai"
#: Supported ``openai`` package versions: the range the fixture tests run against.
MINIMUM_VERSION = (3, 0)
BELOW_MAJOR = 4


def instrument_openai(client: C, qx: Client) -> C:
    """Instrument ``client`` (an ``OpenAI`` or ``AsyncOpenAI``) and return it.

    ``chat.completions.create`` and ``responses.create`` become ``openai.chat.completions`` and
    ``openai.responses`` spans, children of the current span. Nothing happens when ``qx`` is
    disabled, ``openai`` is not installed or unsupported, or ``client`` is not an OpenAI client;
    those cases are logged, never raised.
    """
    if not qx.enabled:
        return client
    try:
        import openai
    except ImportError:
        logger.warning("Qorvexa cannot instrument OpenAI: the openai package is not installed")
        return client
    if not supported_version(openai.__version__, MINIMUM_VERSION, BELOW_MAJOR):
        logger.warning(
            "Qorvexa: openai %s is not supported (need >=3.0,<4); client not instrumented",
            openai.__version__,
        )
        return client
    if not isinstance(client, (openai.OpenAI, openai.AsyncOpenAI)):
        logger.warning("Qorvexa: %s is not an OpenAI client; not instrumented", type(client))
        return client
    try:
        is_async = isinstance(client, openai.AsyncOpenAI)
        chat = client.chat.completions
        _wrap_create(chat, "openai.chat.completions", _observe_chat, qx, is_async=is_async)
        responses = client.responses
        _wrap_create(responses, "openai.responses", _observe_response, qx, is_async=is_async)
    except Exception:  # telemetry must never break the application
        logger.warning("Qorvexa could not instrument the OpenAI client")
    return client


def _observe_chat(span: Span, result: object) -> None:
    """Read a ChatCompletion or a ChatCompletionChunk; chunks carry usage only at the end."""
    usage = getattr(result, "usage", None)
    record_llm(span, PROVIDER, getattr(result, "model", None), openai_usage(usage))


def _observe_response(span: Span, result: object) -> None:
    """Read a Response, or the Response carried by a stream event (final usage on the last)."""
    response = getattr(result, "response", result)
    usage = getattr(response, "usage", None)
    record_llm(span, PROVIDER, getattr(response, "model", None), openai_usage(usage))
    error = getattr(response, "error", None)
    if error is not None:
        code = getattr(error, "code", None)
        span.set_error(code if isinstance(code, str) and code else "ResponseError", _message(error))


def _message(error: object) -> str | None:
    message = getattr(error, "message", None)
    return message if isinstance(message, str) else None


def _wrap_create(
    resource: Any,  # noqa: ANN401
    name: str,
    observer: Observer,
    qx: Client,
    *,
    is_async: bool,
) -> None:
    original = resource.create
    if getattr(original, INSTRUMENTED_MARKER, False):
        return
    wrapper = _async_wrapper if is_async else _sync_wrapper
    instrumented = functools.wraps(original)(wrapper(original, name, observer, qx))
    setattr(instrumented, INSTRUMENTED_MARKER, True)
    resource.create = instrumented


def _open(qx: Client, name: str, kwargs: dict[str, Any]) -> Span | None:
    try:
        span = qx._open_span(name, "llm")
        span.set_llm(PROVIDER, requested_model(kwargs))
        return span
    except Exception:  # telemetry must never break the application
        logger.warning("Qorvexa could not start an OpenAI span; continuing without it")
        return None


def _sync_wrapper(
    original: Callable[..., Any], name: str, observer: Observer, qx: Client
) -> Callable[..., Any]:
    def create(*args: Any, **kwargs: Any) -> Any:  # noqa: ANN401
        span = _open(qx, name, kwargs)
        if span is None:
            return original(*args, **kwargs)
        try:
            result = original(*args, **kwargs)
        except BaseException as exc:
            span.end(exc)
            raise
        if kwargs.get("stream") is True:
            return InstrumentedStream[Any](result, span, observer)
        observe_safely(observer, span, result)
        span.end()
        return result

    return create


def _async_wrapper(
    original: Callable[..., Any], name: str, observer: Observer, qx: Client
) -> Callable[..., Any]:
    async def create(*args: Any, **kwargs: Any) -> Any:  # noqa: ANN401
        span = _open(qx, name, kwargs)
        if span is None:
            return await original(*args, **kwargs)
        try:
            result = await original(*args, **kwargs)
        except BaseException as exc:
            span.end(exc)
            raise
        if kwargs.get("stream") is True:
            return AsyncInstrumentedStream[Any](result, span, observer)
        observe_safely(observer, span, result)
        span.end()
        return result

    return create
