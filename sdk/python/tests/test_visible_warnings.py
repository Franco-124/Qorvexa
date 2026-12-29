"""What an application that does not configure logging sees when nothing is stored."""

from __future__ import annotations

import subprocess
import sys

import pytest

APPLICATION = """
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from qorvexa import Client

class Backend(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(401)
        self.send_header("Content-Length", "0")
        self.end_headers()
    def log_message(self, *args):
        pass

server = HTTPServer(("127.0.0.1", 0), Backend)
threading.Thread(target=server.serve_forever, daemon=True).start()
qx = Client(api_key={api_key!r}, endpoint=f"http://127.0.0.1:{{server.server_port}}")
with qx.trace("work"):
    print("application works")
qx.close()
"""


@pytest.mark.parametrize(
    ("api_key", "message"),
    [
        ("qvx_revoked_key", "the API key is invalid or revoked"),
        (None, "api_key"),
    ],
)
def test_a_problem_with_the_key_is_on_stderr(api_key: str | None, message: str) -> None:
    result = subprocess.run(  # noqa: S603 - runs the fixed script above
        [sys.executable, "-c", APPLICATION.format(api_key=api_key)],
        env={},
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )

    assert result.stdout == "application works\n"
    assert message in result.stderr
    assert "qvx_revoked_key" not in result.stderr
