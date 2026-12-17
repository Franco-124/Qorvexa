"""Provider usage normalization (EVENT_SCHEMA §2.3, ADR 0004): unknown stays None, never 0."""

from types import SimpleNamespace

import pytest

from qorvexa.span import Usage
from qorvexa.usage import anthropic_usage, openai_usage

OPENAI_CASES = [
    pytest.param(
        {
            "prompt_tokens": 1200,
            "completion_tokens": 300,
            "total_tokens": 1500,
            "prompt_tokens_details": {"cached_tokens": 1024, "audio_tokens": 0},
            "completion_tokens_details": {"reasoning_tokens": 128},
        },
        Usage(input_tokens=1200, output_tokens=300, cached_input_tokens=1024, reasoning_tokens=128),
        id="chat-completions-with-details",
    ),
    pytest.param(
        {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
        Usage(input_tokens=12, output_tokens=3),
        id="chat-completions-without-details",
    ),
    pytest.param(
        {
            "input_tokens": 1200,
            "input_tokens_details": {"cached_tokens": 0},
            "output_tokens": 300,
            "output_tokens_details": {"reasoning_tokens": 0},
            "total_tokens": 1500,
        },
        Usage(input_tokens=1200, output_tokens=300, cached_input_tokens=0, reasoning_tokens=0),
        id="responses-api",
    ),
    pytest.param(
        SimpleNamespace(
            prompt_tokens=40,
            completion_tokens=10,
            prompt_tokens_details=SimpleNamespace(cached_tokens=32),
            completion_tokens_details=None,
        ),
        Usage(input_tokens=40, output_tokens=10, cached_input_tokens=32),
        id="sdk-object-attributes",
    ),
    pytest.param(
        {
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "prompt_tokens_details": {"cached_tokens": 64},
        },
        Usage(input_tokens=10, output_tokens=5),
        id="inconsistent-cached-subset-dropped",
    ),
]

ANTHROPIC_CASES = [
    pytest.param(
        {
            "input_tokens": 50,
            "cache_read_input_tokens": 1000,
            "cache_creation_input_tokens": 200,
            "output_tokens": 300,
        },
        Usage(
            input_tokens=1250,
            output_tokens=300,
            cached_input_tokens=1000,
            cache_write_input_tokens=200,
        ),
        id="messages-with-cache-read-and-write",
    ),
    pytest.param(
        {
            "input_tokens": 50,
            "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0,
            "output_tokens": 7,
        },
        Usage(input_tokens=50, output_tokens=7, cached_input_tokens=0, cache_write_input_tokens=0),
        id="messages-cache-zero",
    ),
    pytest.param(
        SimpleNamespace(
            input_tokens=25,
            output_tokens=9,
            cache_read_input_tokens=None,
            cache_creation_input_tokens=None,
        ),
        Usage(input_tokens=25, output_tokens=9),
        id="sdk-object-cache-not-reported",
    ),
    pytest.param(
        {"output_tokens": 9, "cache_read_input_tokens": 100},
        Usage(output_tokens=9, cached_input_tokens=100),
        id="input-unknown-stays-none",
    ),
]


@pytest.mark.parametrize(("raw", "expected"), OPENAI_CASES)
def test_openai_usage_is_normalized(raw: object, expected: Usage) -> None:
    assert openai_usage(raw) == expected


@pytest.mark.parametrize(("raw", "expected"), ANTHROPIC_CASES)
def test_anthropic_usage_is_normalized(raw: object, expected: Usage) -> None:
    assert anthropic_usage(raw) == expected


@pytest.mark.parametrize("normalize", [openai_usage, anthropic_usage])
@pytest.mark.parametrize("raw", [None, {}, {"total_tokens": 5}, "not usage", 42])
def test_missing_or_unrecognized_usage_is_unknown(normalize: object, raw: object) -> None:
    assert normalize(raw) is None  # type: ignore[operator]


@pytest.mark.parametrize("bad", [-1, True, 1.5, "12", None])
def test_invalid_token_counts_become_unknown_not_zero(bad: object) -> None:
    usage = openai_usage({"prompt_tokens": bad, "completion_tokens": 4})

    assert usage == Usage(output_tokens=4)


def test_reasoning_above_output_is_dropped() -> None:
    usage = openai_usage(
        {"input_tokens": 5, "output_tokens": 3, "output_tokens_details": {"reasoning_tokens": 9}}
    )

    assert usage == Usage(input_tokens=5, output_tokens=3)
