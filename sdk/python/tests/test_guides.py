"""The Python code of the guides in ``docs/`` runs, and records what they say.

The blocks of a guide run in order and share their names, as in one program. Both providers
answer with fixtures, and ``Client`` keeps its records in memory.
"""

import re
import threading
from collections import Counter
from pathlib import Path

import anthropic
import httpx2
import openai
import pytest

import qorvexa
from provider_fakes import reply
from qorvexa.testing import RecordingClient

DOCS = Path(__file__).parents[3] / "docs"
BLOCK = re.compile(r"^```python\n(.*?)^```$", re.MULTILINE | re.DOTALL)
FIXTURES = {
    "/v1/chat/completions": "openai/chat_completion",
    "/v1/responses": "openai/response",
    "/v1/messages": "anthropic/message",
}


def _provider(request: httpx2.Request) -> httpx2.Response:
    streamed = b'"stream":true' in request.content.replace(b" ", b"")
    name = FIXTURES[request.url.path]
    return reply(f"{name}_stream.sse" if streamed else f"{name}.json")(request)


def _offline(client: type, http: type) -> type:
    """A subclass of the client of a provider that needs no arguments and no network."""

    def init(self: object) -> None:
        transport = httpx2.MockTransport(_provider)
        client.__init__(self, api_key="test", http_client=http(transport=transport))  # type: ignore[misc]

    return type(client.__name__, (client,), {"__init__": init})


def _run(guide: str, monkeypatch: pytest.MonkeyPatch) -> list[RecordingClient]:
    clients: list[RecordingClient] = []

    def client(capture_content: bool = False) -> RecordingClient:
        clients.append(RecordingClient(capture_content=capture_content))
        return clients[-1]

    monkeypatch.setattr(qorvexa, "Client", client)
    for module, name, http in (
        (openai, "OpenAI", httpx2.Client),
        (openai, "AsyncOpenAI", httpx2.AsyncClient),
        (anthropic, "Anthropic", httpx2.Client),
        (anthropic, "AsyncAnthropic", httpx2.AsyncClient),
    ):
        monkeypatch.setattr(module, name, _offline(getattr(module, name), http))

    path = DOCS / guide
    names: dict[str, object] = {"__name__": "__main__"}
    for block in BLOCK.findall(path.read_text(encoding="utf-8")):
        exec(compile(block, str(path), "exec"), names)  # noqa: S102 - our own documentation
    return clients


@pytest.mark.parametrize(
    ("guide", "kinds"),
    [
        ("QUICKSTART.md", {"trace": 1, "tool": 1, "llm": 1}),
        ("guides/OPENAI.md", {"trace": 1, "llm": 5}),
        ("guides/ANTHROPIC.md", {"trace": 1, "llm": 5}),
        (
            "guides/INSTRUMENTATION.md",
            {"trace": 9, "agent": 4, "tool": 5, "retrieval": 1, "llm": 1, None: 1},
        ),
    ],
)
def test_the_code_of_a_guide_records_what_it_says(
    guide: str,
    kinds: dict[str | None, int],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    clients = _run(guide, monkeypatch)

    records = [record for client in clients for record in client.records]
    assert Counter(record.get("kind") for record in records) == kinds
    # The clients of other tests can still be sending in their own threads.
    here = threading.get_ident()
    warnings = [record.message for record in caplog.records if record.thread == here]
    assert warnings == []
    for record in records:
        if record.get("kind") == "llm":
            assert record["llm"]["usage"]["input_tokens"] is not None  # type: ignore[index]
