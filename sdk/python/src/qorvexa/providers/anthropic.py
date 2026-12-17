"""``instrument_anthropic``: record Anthropic Messages calls of one client as ``kind="llm"`` spans.

Only the given ``Anthropic`` / ``AsyncAnthropic`` instance is changed; the ``anthropic`` module and
other instances are untouched. Request arguments and responses pass through unchanged
(``docs/SDK_API.md`` §4). Usage is normalized with cache reads and writes counted as input
(``docs/EVENT_SCHEMA.md`` §2.3).
"""

from __future__ import annotations

import functools
import logging
from typing import Any, TypeVar

from qorvexa.client import Client
from qorvexa.providers._common import CallSpec, jsonable, load_provider, record_llm, wrap_create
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

    ``messages.create`` becomes an ``anthropic.messages`` span, child of the current span,
    streaming included. Nothing happens when ``qx`` is disabled, ``anthropic`` is not installed or
    unsupported, or ``client`` is not an Anthropic client; those cases are logged, never raised.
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
            self._merge_usage(span, getattr(item, "usage", None), model=None)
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
        self._merge_usage(span, getattr(message, "usage", None), getattr(message, "model", None))
        content = getattr(message, "content", None)
        if self._capture and isinstance(content, list) and content:
            self._output = jsonable(content)

    def _merge_usage(self, span: Span, usage: object, model: object) -> None:
        """Later reports override earlier ones field by field; missing fields keep their value."""
        reported = {name: getattr(usage, name, None) for name in _USAGE_FIELDS}
        known = {name: value for name, value in reported.items() if value is not None}
        self._usage = {**self._usage, **known}
        record_llm(span, PROVIDER, model, anthropic_usage(self._usage))


def _message_input(kwargs: dict[str, Any]) -> object:
    messages = jsonable(kwargs.get("messages"))
    system = kwargs.get("system")
    if system is None:
        return messages
    return {"system": jsonable(system), "messages": messages}
