"""Serve provider fixtures through ``httpx2.MockTransport`` so the real provider SDK parses them.

Fixtures in ``tests/fixtures/<provider>`` follow each API's documented response shapes.
"""

from collections.abc import Callable
from pathlib import Path

import httpx2

from qorvexa.records import Record
from qorvexa.testing import RecordingClient

FIXTURES = Path(__file__).parent / "fixtures"
Handler = Callable[[httpx2.Request], httpx2.Response]


def reply(fixture: str, status: int = 200) -> Handler:
    """Answer every request with ``fixtures/<fixture>`` (SSE when it ends in ``.sse``)."""
    body = (FIXTURES / fixture).read_bytes()
    content_type = "text/event-stream" if fixture.endswith(".sse") else "application/json"

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, content=body, headers={"content-type": content_type})

    return handler


def bad_request(request: httpx2.Request) -> httpx2.Response:
    """A 400 in the error shape both providers share."""
    return httpx2.Response(400, json={"error": {"message": "bad", "type": "invalid_request_error"}})


def llm_spans(qx: RecordingClient) -> list[Record]:
    return [r for r in qx.records if r.get("kind") == "llm"]
