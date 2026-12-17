"""Convert provider usage reports into normalized :class:`~qorvexa.span.Usage`.

The mapping is ``docs/EVENT_SCHEMA.md`` §2.3 and ADR 0004: ``input_tokens`` counts **all** input
tokens (cache reads and writes included) and ``output_tokens`` all output tokens (reasoning
included). A value the provider did not report, or reported malformed, stays ``None``; it is never
defaulted to ``0``. A subset that exceeds its total is dropped, because the backend rejects it.

Both functions accept the provider SDK's response objects (attribute access) or plain dicts, and
return ``None`` when nothing usable is reported. They never raise.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

from qorvexa.span import Usage

logger = logging.getLogger("qorvexa")


def openai_usage(raw: object) -> Usage | None:
    """Normalize ``usage`` from OpenAI Chat Completions or the Responses API."""
    if _field(raw, "prompt_tokens") is not None or _field(raw, "completion_tokens") is not None:
        input_name, output_name = "prompt_tokens", "completion_tokens"
    else:
        input_name, output_name = "input_tokens", "output_tokens"
    return _consistent(
        input_tokens=_tokens(raw, input_name),
        output_tokens=_tokens(raw, output_name),
        cached_input_tokens=_tokens(_field(raw, f"{input_name}_details"), "cached_tokens"),
        cache_write_input_tokens=None,  # not reported by OpenAI
        reasoning_tokens=_tokens(_field(raw, f"{output_name}_details"), "reasoning_tokens"),
    )


def anthropic_usage(raw: object) -> Usage | None:
    """Normalize ``usage`` from Anthropic Messages, adding cache reads and writes to the input."""
    uncached = _tokens(raw, "input_tokens")
    cache_read = _tokens(raw, "cache_read_input_tokens")
    cache_write = _tokens(raw, "cache_creation_input_tokens")
    return _consistent(
        input_tokens=None
        if uncached is None
        else uncached + (cache_read or 0) + (cache_write or 0),
        output_tokens=_tokens(raw, "output_tokens"),
        cached_input_tokens=cache_read,
        cache_write_input_tokens=cache_write,
        reasoning_tokens=None,  # included in output_tokens, not reported separately
    )


def _consistent(
    *,
    input_tokens: int | None,
    output_tokens: int | None,
    cached_input_tokens: int | None,
    cache_write_input_tokens: int | None,
    reasoning_tokens: int | None,
) -> Usage | None:
    """Build the Usage, dropping subsets larger than their known total (EVENT_SCHEMA §2.2)."""
    cache_total = (cached_input_tokens or 0) + (cache_write_input_tokens or 0)
    if input_tokens is not None and cache_total > input_tokens:
        logger.debug("Qorvexa usage: cache tokens exceed input tokens, cache counts dropped")
        cached_input_tokens = cache_write_input_tokens = None
    if (
        output_tokens is not None
        and reasoning_tokens is not None
        and reasoning_tokens > output_tokens
    ):
        logger.debug("Qorvexa usage: reasoning tokens exceed output tokens, dropped")
        reasoning_tokens = None
    usage = Usage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=cached_input_tokens,
        cache_write_input_tokens=cache_write_input_tokens,
        reasoning_tokens=reasoning_tokens,
    )
    return None if usage == Usage() else usage


def _tokens(raw: object, name: str) -> int | None:
    value = _field(raw, name)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _field(raw: object, name: str) -> object:
    if raw is None or isinstance(raw, (str, bytes, int, float)):
        return None
    if isinstance(raw, Mapping):
        return raw.get(name)
    return getattr(raw, name, None)
