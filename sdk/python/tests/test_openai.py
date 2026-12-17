"""instrument_openai: Chat Completions become llm spans; the app sees the same responses.

Fixtures in ``tests/fixtures/openai`` follow the OpenAI API response shapes; they are served
through ``httpx2.MockTransport`` so the real ``openai`` SDK parses them.
"""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path

import httpx2
import openai
import pytest
from openai.types.chat import ChatCompletionMessageParam

from qorvexa import Client, instrument_openai
from qorvexa.records import Record
from qorvexa.testing import RecordingClient

FIXTURES = Path(__file__).parent / "fixtures" / "openai"
MESSAGES: list[ChatCompletionMessageParam] = [{"role": "user", "content": "Where is my order?"}]
REPORTED_MODEL = "gpt-4.1-mini-2025-04-14"
FULL_USAGE = {
    "input_tokens": 1000,
    "output_tokens": 500,
    "cached_input_tokens": 200,
    "cache_write_input_tokens": None,
    "reasoning_tokens": 0,
}


def _reply(fixture: str, status: int = 200) -> Callable[[httpx2.Request], httpx2.Response]:
    body = (FIXTURES / fixture).read_bytes()
    content_type = "text/event-stream" if fixture.endswith(".sse") else "application/json"

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, content=body, headers={"content-type": content_type})

    return handler


def _error(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(400, json={"error": {"message": "bad", "type": "invalid_request_error"}})


def _sync(handler: Callable[[httpx2.Request], httpx2.Response]) -> openai.OpenAI:
    transport = httpx2.MockTransport(handler)
    return openai.OpenAI(
        api_key="sk-test",
        base_url="http://openai.test/v1",
        max_retries=0,
        http_client=httpx2.Client(transport=transport),
    )


def _async(handler: Callable[[httpx2.Request], httpx2.Response]) -> openai.AsyncOpenAI:
    transport = httpx2.MockTransport(handler)
    return openai.AsyncOpenAI(
        api_key="sk-test",
        base_url="http://openai.test/v1",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=transport),
    )


def _llm_spans(qx: RecordingClient) -> list[Record]:
    return [r for r in qx.records if r.get("kind") == "llm"]


def test_chat_completion_becomes_llm_child_span_and_response_is_unchanged() -> None:
    qx = RecordingClient()
    client = _sync(_reply("chat_completion.json"))
    plain = _sync(_reply("chat_completion.json")).chat.completions.create(
        model="gpt-4.1-mini", messages=MESSAGES
    )

    instrumented = instrument_openai(client, qx)
    with qx.trace("support") as root:
        response = client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES)

    assert instrumented is client
    assert response.model_dump() == plain.model_dump()
    (span,) = _llm_spans(qx)
    assert span["name"] == "openai.chat.completions"
    assert span["parent_span_id"] == root.span_id
    assert span["status"] == "success"
    assert span["llm"] == {
        "provider": "openai",
        "model": REPORTED_MODEL,
        "usage": FULL_USAGE,
        "reported_cost": None,
    }
    assert span["content"] is None


def test_async_chat_completion_is_recorded() -> None:
    qx = RecordingClient()
    client = instrument_openai(_async(_reply("chat_completion.json")), qx)

    response = asyncio.run(client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES))

    assert response.choices[0].message.content == "Your order shipped yesterday."
    (span,) = _llm_spans(qx)
    assert span["llm"]["usage"] == FULL_USAGE  # type: ignore[index]


def test_stream_is_passed_through_and_span_ends_when_exhausted() -> None:
    qx = RecordingClient()
    client = instrument_openai(_sync(_reply("chat_completion_stream.sse")), qx)

    stream = client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=MESSAGES,
        stream=True,
        stream_options={"include_usage": True},
    )
    assert _llm_spans(qx) == []  # still open while the app reads the stream
    text = "".join(c.choices[0].delta.content or "" for c in stream if c.choices)

    assert text == "Your order shipped yesterday."
    (span,) = _llm_spans(qx)
    assert span["llm"]["model"] == REPORTED_MODEL  # type: ignore[index]
    assert span["llm"]["usage"] == FULL_USAGE  # type: ignore[index]


def test_stream_without_include_usage_records_usage_as_unknown() -> None:
    qx = RecordingClient()
    client = instrument_openai(_sync(_reply("chat_completion_stream_no_usage.sse")), qx)

    with client.chat.completions.create(
        model="gpt-4.1-mini", messages=MESSAGES, stream=True
    ) as stream:
        chunks = list(stream)

    assert len(chunks) == 4
    (span,) = _llm_spans(qx)
    assert span["status"] == "success"
    assert span["llm"]["usage"] is None  # type: ignore[index]


def test_closing_a_stream_early_ends_the_span_once() -> None:
    qx = RecordingClient()
    client = instrument_openai(_sync(_reply("chat_completion_stream.sse")), qx)

    stream = client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES, stream=True)
    next(stream)
    stream.close()
    stream.close()

    assert len(_llm_spans(qx)) == 1
    assert stream.response.is_closed  # other attributes still reach the provider's stream


def test_async_stream_is_recorded_when_exhausted() -> None:
    qx = RecordingClient()
    client = instrument_openai(_async(_reply("chat_completion_stream.sse")), qx)

    async def read() -> int:
        stream = await client.chat.completions.create(
            model="gpt-4.1-mini", messages=MESSAGES, stream=True
        )
        async with stream:
            return len([chunk async for chunk in stream])

    assert asyncio.run(read()) == 5
    (span,) = _llm_spans(qx)
    assert span["llm"]["usage"] == FULL_USAGE  # type: ignore[index]


def test_provider_error_propagates_and_span_records_requested_model() -> None:
    qx = RecordingClient()
    client = instrument_openai(_sync(_error), qx)

    with pytest.raises(openai.BadRequestError):
        client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES)

    (span,) = _llm_spans(qx)
    assert span["status"] == "error"
    assert span["error"]["type"] == "BadRequestError"  # type: ignore[index]
    assert span["llm"] == {
        "provider": "openai",
        "model": "gpt-4.1-mini",
        "usage": None,
        "reported_cost": None,
    }


def test_instrumenting_twice_records_one_span_per_call() -> None:
    qx = RecordingClient()
    client = instrument_openai(instrument_openai(_sync(_reply("chat_completion.json")), qx), qx)

    client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES)

    assert len(_llm_spans(qx)) == 1


def test_other_client_instances_are_untouched() -> None:
    qx = RecordingClient()
    instrument_openai(_sync(_reply("chat_completion.json")), qx)

    _sync(_reply("chat_completion.json")).chat.completions.create(
        model="gpt-4.1-mini", messages=MESSAGES
    )

    assert qx.records == []


def test_disabled_client_leaves_provider_client_unchanged() -> None:
    client = _sync(_reply("chat_completion.json"))
    create = client.chat.completions.create

    instrument_openai(client, Client(enabled=False))

    assert client.chat.completions.create == create


@pytest.mark.parametrize("version", ["0.28.1", "2.9.0", "4.0.0", "dev"])
def test_unsupported_openai_version_logs_warning_and_skips(
    version: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(openai, "__version__", version)
    qx = RecordingClient()
    client = instrument_openai(_sync(_reply("chat_completion.json")), qx)

    client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES)

    assert qx.records == []
    assert f"openai {version} is not supported" in caplog.text


def test_non_openai_object_is_returned_unchanged(caplog: pytest.LogCaptureFixture) -> None:
    thing = object()

    assert instrument_openai(thing, RecordingClient()) is thing
    assert "not an OpenAI client" in caplog.text


def test_telemetry_failure_never_breaks_the_call(monkeypatch: pytest.MonkeyPatch) -> None:
    qx = RecordingClient()
    client = instrument_openai(_sync(_reply("chat_completion.json")), qx)

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("qorvexa.providers.openai.openai_usage", broken)
    response = client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES)

    assert response.model == REPORTED_MODEL
    (span,) = _llm_spans(qx)
    assert span["status"] == "success"


RESPONSES_USAGE = {**FULL_USAGE, "reasoning_tokens": 64}


def test_response_becomes_llm_span_and_is_unchanged() -> None:
    qx = RecordingClient()
    plain = _sync(_reply("response.json")).responses.create(model="gpt-4.1-mini", input="Hi")
    client = instrument_openai(_sync(_reply("response.json")), qx)

    with qx.trace("support") as root:
        response = client.responses.create(model="gpt-4.1-mini", input="Hi")

    assert response.model_dump() == plain.model_dump()
    (span,) = _llm_spans(qx)
    assert span["name"] == "openai.responses"
    assert span["parent_span_id"] == root.span_id
    assert span["status"] == "success"
    assert span["llm"]["model"] == REPORTED_MODEL  # type: ignore[index]
    assert span["llm"]["usage"] == RESPONSES_USAGE  # type: ignore[index]


def test_async_response_is_recorded() -> None:
    qx = RecordingClient()
    client = instrument_openai(_async(_reply("response.json")), qx)

    response = asyncio.run(client.responses.create(model="gpt-4.1-mini", input="Hi"))

    assert response.output_text == "Your order shipped yesterday."
    (span,) = _llm_spans(qx)
    assert span["llm"]["usage"] == RESPONSES_USAGE  # type: ignore[index]


def test_response_stream_reads_usage_from_the_completed_event() -> None:
    qx = RecordingClient()
    client = instrument_openai(_sync(_reply("response_stream.sse")), qx)

    stream = client.responses.create(model="gpt-4.1-mini", input="Hi", stream=True)
    types = [event.type for event in stream]

    assert types[-1] == "response.completed"
    (span,) = _llm_spans(qx)
    assert span["status"] == "success"
    assert span["llm"]["model"] == REPORTED_MODEL  # type: ignore[index]
    assert span["llm"]["usage"] == RESPONSES_USAGE  # type: ignore[index]


def test_async_response_stream_is_recorded() -> None:
    qx = RecordingClient()
    client = instrument_openai(_async(_reply("response_stream.sse")), qx)

    async def read() -> int:
        stream = await client.responses.create(model="gpt-4.1-mini", input="Hi", stream=True)
        return len([event async for event in stream])

    assert asyncio.run(read()) == 4
    (span,) = _llm_spans(qx)
    assert span["llm"]["usage"] == RESPONSES_USAGE  # type: ignore[index]


def test_failed_response_stream_marks_the_span_as_error() -> None:
    qx = RecordingClient()
    client = instrument_openai(_sync(_reply("response_stream_failed.sse")), qx)

    events = list(client.responses.create(model="gpt-4.1-mini", input="Hi", stream=True))

    assert events[-1].type == "response.failed"
    (span,) = _llm_spans(qx)
    assert span["status"] == "error"
    assert span["error"] == {"type": "server_error", "message": "The model failed to respond."}
    assert span["llm"]["usage"] is None  # type: ignore[index]


def test_content_is_captured_only_with_capture_content() -> None:
    qx = RecordingClient(capture_content=True)
    client = instrument_openai(_sync(_reply("chat_completion.json")), qx)

    client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES)

    (span,) = _llm_spans(qx)
    content = span["content"]
    assert content["input"] == MESSAGES  # type: ignore[index]
    (message,) = content["output"]  # type: ignore[index]
    assert message["role"] == "assistant"
    assert message["content"] == "Your order shipped yesterday."


def test_streamed_chat_content_is_the_joined_text() -> None:
    qx = RecordingClient(capture_content=True)
    client = instrument_openai(_sync(_reply("chat_completion_stream.sse")), qx)

    list(client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES, stream=True))

    (span,) = _llm_spans(qx)
    assert span["content"] == {
        "input": MESSAGES,
        "output": [{"role": "assistant", "content": "Your order shipped yesterday."}],
    }


@pytest.mark.parametrize("fixture", ["response.json", "response_stream.sse"])
def test_response_content_is_input_and_output_items(fixture: str) -> None:
    qx = RecordingClient(capture_content=True)
    client = instrument_openai(_sync(_reply(fixture)), qx)

    stream = fixture.endswith(".sse")
    result = client.responses.create(
        model="gpt-4.1-mini", input="Hi", instructions="Be brief.", stream=stream
    )
    if stream:
        list(result)

    (span,) = _llm_spans(qx)
    content = span["content"]
    assert content["input"] == {"instructions": "Be brief.", "input": "Hi"}  # type: ignore[index]
    (item,) = content["output"]  # type: ignore[index]
    assert item["content"][0]["text"] == "Your order shipped yesterday."


def test_content_input_never_consumes_caller_iterables_and_survives_errors() -> None:
    qx = RecordingClient(capture_content=True)
    client = instrument_openai(_sync(_error), qx)

    with pytest.raises(openai.BadRequestError):
        client.chat.completions.create(model="gpt-4.1-mini", messages=iter(MESSAGES))

    (span,) = _llm_spans(qx)
    assert span["content"] == {"input": "<list_iterator>", "output": None}


def test_provider_objects_in_input_are_recorded_as_json() -> None:
    qx = RecordingClient(capture_content=True)
    client = instrument_openai(_sync(_reply("chat_completion.json")), qx)
    previous = client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES)
    qx.clear()

    client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[*MESSAGES, previous.choices[0].message],  # type: ignore[list-item]
    )

    (span,) = _llm_spans(qx)
    assert span["content"]["input"][1]["content"] == "Your order shipped yesterday."  # type: ignore[index]
    json.dumps(span)


def test_unreadable_request_content_never_breaks_the_call(monkeypatch: pytest.MonkeyPatch) -> None:
    qx = RecordingClient(capture_content=True)
    client = instrument_openai(_sync(_reply("chat_completion.json")), qx)

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("qorvexa.providers.openai.jsonable", broken)
    response = client.chat.completions.create(model="gpt-4.1-mini", messages=MESSAGES)

    assert response.model == REPORTED_MODEL
