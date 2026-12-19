"""Shared fixtures for the SDK test suite."""

import json
import os
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


@pytest.fixture(autouse=True)
def _isolate_qorvexa_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove ambient QORVEXA_* variables so tests never depend on the developer's shell."""
    for name in list(os.environ):
        if name.startswith("QORVEXA_"):
            monkeypatch.delenv(name)


@dataclass
class FakeIngest:
    """A local HTTP server standing in for ``POST /api/v1/events/batch``."""

    url: str
    requests: list[tuple[dict[str, str], dict[str, object]]] = field(default_factory=list)
    status: int = 202
    statuses: list[int] = field(default_factory=list)  # answered first, one per request
    retry_after: str | None = None
    delay: float = 0.0  # seconds to wait before answering, to provoke client timeouts

    def records(self) -> list[dict[str, object]]:
        return [r for _, body in self.requests for r in body["records"]]  # type: ignore[attr-defined]


@pytest.fixture
def fake_ingest() -> Iterator[FakeIngest]:
    state = FakeIngest(url="")

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state.requests.append((dict(self.headers), body))
            status = state.statuses.pop(0) if state.statuses else state.status
            reply = json.dumps({"accepted": len(body["records"]), "duplicates": 0, "rejected": []})
            time.sleep(state.delay)
            try:
                self.send_response(status)
                if state.retry_after is not None:
                    self.send_header("Retry-After", state.retry_after)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(reply.encode())
            except OSError:  # the client already gave up (timeout tests)
                pass

        def log_message(self, format: str, *args: object) -> None:
            """Keep test output quiet."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    yield state
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture
def unreachable_endpoint() -> str:
    """An endpoint on a free local port where nothing listens: connections are refused."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return f"http://127.0.0.1:{port}"
