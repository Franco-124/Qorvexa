"""``instrument_openai``: record OpenAI calls of one client instance as ``kind="llm"`` spans.

Only the given ``OpenAI`` / ``AsyncOpenAI`` instance is changed, by replacing ``create`` on its
own resource objects; the ``openai`` module and other instances are untouched. Request arguments
and responses pass through unchanged (``docs/SDK_API.md`` §4, ``docs/ARCHITECTURE.md`` §4.1).
"""

from __future__ import annotations

import functools
import logging
from typing import Any, TypeVar

from qorvexa.client import Client
from qorvexa.providers._common import (
    CallSpec,
    jsonable,
    load_provider,
    record_llm,
    wrap_create,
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
    openai = load_provider(qx, PROVIDER, MINIMUM_VERSION, BELOW_MAJOR)
    if openai is None:
        return client
    if not isinstance(client, (openai.OpenAI, openai.AsyncOpenAI)):
        logger.warning("Qorvexa: %s is not an OpenAI client; not instrumented", type(client))
        return client
    try:
        is_async = isinstance(client, openai.AsyncOpenAI)
        capture = qx.settings.capture_content
        chat = functools.partial(_ChatObserver, capture=capture)
        responses = functools.partial(_ResponseObserver, capture=capture)
        wrap_create(
            client.chat.completions,
            CallSpec("openai.chat.completions", PROVIDER, chat, qx),
            is_async,
        )
        wrap_create(
            client.responses, CallSpec("openai.responses", PROVIDER, responses, qx), is_async
        )
    except Exception:  # telemetry must never break the application
        logger.warning("Qorvexa could not instrument the OpenAI client")
    return client


class _ChatObserver:
    """Reads ChatCompletions and chunks; chunks carry usage only at the end of the stream."""

    def __init__(self, kwargs: dict[str, Any], *, capture: bool) -> None:
        self._capture = capture
        self._input = jsonable(kwargs.get("messages")) if capture else None
        self._messages: list[object] = []
        self._deltas: dict[int, list[str]] = {}

    def observe(self, span: Span, result: object) -> None:
        usage = openai_usage(getattr(result, "usage", None))
        record_llm(span, PROVIDER, getattr(result, "model", None), usage)
        if self._capture:
            for choice in getattr(result, "choices", None) or []:
                self._read_choice(choice)

    def _read_choice(self, choice: object) -> None:
        message = getattr(choice, "message", None)
        if message is not None:
            self._messages.append(jsonable(message))
        delta = getattr(getattr(choice, "delta", None), "content", None)
        if isinstance(delta, str):
            self._deltas.setdefault(getattr(choice, "index", 0), []).append(delta)

    def finish(self, span: Span) -> None:
        if not self._capture:
            return
        streamed = [
            {"role": "assistant", "content": "".join(parts)}
            for _, parts in sorted(self._deltas.items())
        ]
        output = self._messages or streamed or None
        span.set_content(input=self._input, output=output)


class _ResponseObserver:
    """Reads a Response, or the Response carried by stream events (usage on the last one)."""

    def __init__(self, kwargs: dict[str, Any], *, capture: bool) -> None:
        self._capture = capture
        self._input = _response_input(kwargs) if capture else None
        self._output: object = None

    def observe(self, span: Span, result: object) -> None:
        response = getattr(result, "response", result)
        usage = openai_usage(getattr(response, "usage", None))
        record_llm(span, PROVIDER, getattr(response, "model", None), usage)
        error = getattr(response, "error", None)
        if error is not None:
            code = getattr(error, "code", None)
            span.set_error(
                code if isinstance(code, str) and code else "ResponseError", _message(error)
            )
        output = getattr(response, "output", None)
        if self._capture and isinstance(output, list) and output:
            self._output = jsonable(output)

    def finish(self, span: Span) -> None:
        if self._capture:
            span.set_content(input=self._input, output=self._output)


def _response_input(kwargs: dict[str, Any]) -> object:
    content = jsonable(kwargs.get("input"))
    instructions = kwargs.get("instructions")
    if isinstance(instructions, str):
        return {"instructions": instructions, "input": content}
    return content


def _message(error: object) -> str | None:
    message = getattr(error, "message", None)
    return message if isinstance(message, str) else None
