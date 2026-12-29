"""instrument_anthropic: Messages calls become llm spans with cache usage; responses unchanged.

Fixtures in ``tests/fixtures/anthropic`` follow the Anthropic Messages API response shapes.
"""

import asyncio

import anthropic
import httpx2
import pytest
from anthropic.types import MessageParam

from provider_fakes import Handler, bad_request, llm_spans, reply
from qorvexa import instrument_anthropic
from qorvexa.testing import RecordingClient

MESSAGES: list[MessageParam] = [{"role": "user", "content": "Where is my order?"}]
MODEL = "claude-sonnet-4-5"
REPORTED_MODEL = "claude-sonnet-4-5-20250929"
CACHE_USAGE = {
    "input_tokens": 1000,  # 50 uncached + 750 cache reads + 200 cache writes
    "output_tokens": 120,
    "cached_input_tokens": 750,
    "cache_write_input_tokens": 200,
    "reasoning_tokens": None,
}


def _sync(handler: Handler) -> anthropic.Anthropic:
    transport = httpx2.MockTransport(handler)
    return anthropic.Anthropic(
        api_key="sk-ant-test",
        base_url="http://anthropic.test",
        max_retries=0,
        http_client=httpx2.Client(transport=transport),
    )


def _async(handler: Handler) -> anthropic.AsyncAnthropic:
    transport = httpx2.MockTransport(handler)
    return anthropic.AsyncAnthropic(
        api_key="sk-ant-test",
        base_url="http://anthropic.test",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=transport),
    )


def test_message_becomes_llm_child_span_with_cache_usage() -> None:
    qx = RecordingClient()
    plain = _sync(reply("anthropic/message.json")).messages.create(
        model=MODEL, max_tokens=256, messages=MESSAGES
    )
    client = _sync(reply("anthropic/message.json"))

    assert instrument_anthropic(client, qx) is client
    with qx.trace("support") as root:
        message = client.messages.create(model=MODEL, max_tokens=256, messages=MESSAGES)

    assert message.model_dump() == plain.model_dump()
    (span,) = llm_spans(qx)
    assert span["name"] == "anthropic.messages"
    assert span["parent_span_id"] == root.span_id
    assert span["status"] == "success"
    assert span["llm"] == {
        "provider": "anthropic",
        "model": REPORTED_MODEL,
        "usage": CACHE_USAGE,
        "reported_cost": None,
    }
    assert span["content"] is None


def test_async_message_is_recorded() -> None:
    qx = RecordingClient()
    client = instrument_anthropic(_async(reply("anthropic/message.json")), qx)

    message = asyncio.run(client.messages.create(model=MODEL, max_tokens=256, messages=MESSAGES))

    assert message.stop_reason == "end_turn"
    (span,) = llm_spans(qx)
    assert span["llm"]["usage"] == CACHE_USAGE  # type: ignore[index]


def test_streamed_message_merges_start_and_delta_usage() -> None:
    qx = RecordingClient()
    client = instrument_anthropic(_sync(reply("anthropic/message_stream.sse")), qx)

    stream = client.messages.create(model=MODEL, max_tokens=256, messages=MESSAGES, stream=True)
    types = [event.type for event in stream]

    assert types[0] == "message_start"
    assert types[-1] == "message_stop"
    (span,) = llm_spans(qx)
    assert span["llm"]["model"] == REPORTED_MODEL  # type: ignore[index]
    assert span["llm"]["usage"] == CACHE_USAGE  # type: ignore[index]


def test_async_streamed_message_is_recorded() -> None:
    qx = RecordingClient()
    client = instrument_anthropic(_async(reply("anthropic/message_stream.sse")), qx)

    async def read() -> int:
        stream = await client.messages.create(
            model=MODEL, max_tokens=256, messages=MESSAGES, stream=True
        )
        async with stream:
            return len([event async for event in stream])

    assert asyncio.run(read()) == 7  # the SDK drops the "ping" event
    (span,) = llm_spans(qx)
    assert span["llm"]["usage"] == CACHE_USAGE  # type: ignore[index]


def test_provider_error_propagates_and_span_records_requested_model() -> None:
    qx = RecordingClient()
    client = instrument_anthropic(_sync(bad_request), qx)

    with pytest.raises(anthropic.BadRequestError):
        client.messages.create(model=MODEL, max_tokens=256, messages=MESSAGES)

    (span,) = llm_spans(qx)
    assert span["status"] == "error"
    assert span["error"]["type"] == "BadRequestError"  # type: ignore[index]
    assert span["llm"]["model"] == MODEL  # type: ignore[index]
    assert span["llm"]["usage"] is None  # type: ignore[index]


@pytest.mark.parametrize("fixture", ["message.json", "message_stream.sse"])
def test_content_is_system_messages_and_output_blocks(fixture: str) -> None:
    qx = RecordingClient(capture_content=True)
    client = instrument_anthropic(_sync(reply(f"anthropic/{fixture}")), qx)

    stream = fixture.endswith(".sse")
    result = client.messages.create(
        model=MODEL, max_tokens=256, system="Be brief.", messages=MESSAGES, stream=stream
    )
    if stream:
        list(result)

    (span,) = llm_spans(qx)
    assert span["content"] == {
        "input": {"system": "Be brief.", "messages": MESSAGES},
        "output": [{"type": "text", "text": "Your order shipped yesterday."}],
    }


def test_other_instances_and_unsupported_versions_are_untouched(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    qx = RecordingClient()
    instrument_anthropic(_sync(reply("anthropic/message.json")), qx)
    _sync(reply("anthropic/message.json")).messages.create(
        model=MODEL, max_tokens=256, messages=MESSAGES
    )
    monkeypatch.setattr(anthropic, "__version__", "1.9.0")
    old = instrument_anthropic(_sync(reply("anthropic/message.json")), qx)
    old.messages.create(model=MODEL, max_tokens=256, messages=MESSAGES)

    assert qx.records == []
    assert "anthropic 1.9.0 is not supported" in caplog.text


def test_non_anthropic_object_is_returned_unchanged(caplog: pytest.LogCaptureFixture) -> None:
    thing = object()

    assert instrument_anthropic(thing, RecordingClient()) is thing
    assert "not an Anthropic client" in caplog.text


def test_stream_helper_records_the_final_message_when_the_block_exits() -> None:
    qx = RecordingClient(capture_content=True)
    client = instrument_anthropic(_sync(reply("anthropic/message_stream.sse")), qx)

    with client.messages.stream(model=MODEL, max_tokens=256, messages=MESSAGES) as stream:
        text = "".join(stream.text_stream)
        assert llm_spans(qx) == []  # still open inside the block
        final = stream.get_final_message()

    assert text == "Your order shipped yesterday."
    assert final.usage.cache_read_input_tokens == 750
    (span,) = llm_spans(qx)
    assert span["name"] == "anthropic.messages"
    assert span["status"] == "success"
    assert span["llm"]["model"] == REPORTED_MODEL  # type: ignore[index]
    assert span["llm"]["usage"] == CACHE_USAGE  # type: ignore[index]
    assert span["content"]["output"] == [  # type: ignore[index]
        {"type": "text", "text": "Your order shipped yesterday."}
    ]


def test_async_stream_helper_is_recorded() -> None:
    qx = RecordingClient()
    client = instrument_anthropic(_async(reply("anthropic/message_stream.sse")), qx)

    async def read() -> str:
        async with client.messages.stream(model=MODEL, max_tokens=256, messages=MESSAGES) as stream:
            return await stream.get_final_text()

    assert asyncio.run(read()) == "Your order shipped yesterday."
    (span,) = llm_spans(qx)
    assert span["llm"]["usage"] == CACHE_USAGE  # type: ignore[index]


@pytest.mark.parametrize("helper", [True, False])
def test_output_tokens_of_an_abandoned_stream_are_unknown(helper: bool) -> None:
    """The first event says 1 output token, long before the real number is known."""
    qx = RecordingClient()
    client = instrument_anthropic(_sync(reply("anthropic/message_stream.sse")), qx)

    if helper:
        with client.messages.stream(model=MODEL, max_tokens=256, messages=MESSAGES) as stream:
            next(iter(stream.text_stream))
    else:
        with client.messages.create(
            model=MODEL, max_tokens=256, messages=MESSAGES, stream=True
        ) as events:
            next(iter(events))

    (span,) = llm_spans(qx)
    assert span["llm"]["usage"] == {**CACHE_USAGE, "output_tokens": None}  # type: ignore[index]


def test_stream_helper_request_error_propagates_and_marks_the_span() -> None:
    qx = RecordingClient()
    client = instrument_anthropic(_sync(bad_request), qx)

    with (
        pytest.raises(anthropic.BadRequestError),
        client.messages.stream(model=MODEL, max_tokens=256, messages=MESSAGES),
    ):
        pass

    (span,) = llm_spans(qx)
    assert span["status"] == "error"
    assert span["llm"]["model"] == MODEL  # type: ignore[index]


def test_application_error_inside_the_block_is_not_a_provider_error() -> None:
    qx = RecordingClient()
    client = instrument_anthropic(_sync(reply("anthropic/message_stream.sse")), qx)

    def read_then_fail() -> None:
        with client.messages.stream(model=MODEL, max_tokens=256, messages=MESSAGES) as stream:
            stream.until_done()
            raise KeyError("app bug")

    with pytest.raises(KeyError):
        read_then_fail()

    (span,) = llm_spans(qx)
    assert span["status"] == "success"
    assert span["llm"]["usage"] == CACHE_USAGE  # type: ignore[index]
