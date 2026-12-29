"""A real backend with its own database, reached through links that the tests can break."""

import asyncio
import os
import signal
import socket
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import asyncpg
import httpx
import pytest
from app.auth.api_keys import new_api_key
from app.auth.tokens import hash_token

from link import Link, State

BACKEND = Path(__file__).parents[1] / "backend"
DATABASE_URL = "QORVEXA_TEST_DATABASE_URL"


def wait_until(condition: Callable[[], bool], timeout: float = 20) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.05)


@dataclass(frozen=True)
class Project:
    """What the backend stored for one API key."""

    id: uuid.UUID
    key: str
    database: str

    def query(self, statement: str) -> list[tuple[Any, ...]]:
        """Rows of ``statement``, where ``$1`` is the project."""
        return _sql(self.database, statement, self.id)

    def stored(self) -> dict[str, int]:
        rows = self.query("SELECT name, count(*) FROM spans WHERE project_id = $1 GROUP BY name")
        return dict(rows)


@dataclass
class Platform:
    network: Link  # SDK to backend
    database: Link  # backend to PostgreSQL
    direct_url: str  # the backend, past the network link
    database_url: str
    server: subprocess.Popen[bytes]
    start: Callable[[], subprocess.Popen[bytes]] = field(repr=False)

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.network.port}"

    def is_alive(self) -> bool:
        with httpx.Client(timeout=2) as http:
            return http.get(f"{self.direct_url}/health").status_code == 200

    def is_ready(self) -> bool:
        with httpx.Client(timeout=5) as http:
            try:
                return http.get(f"{self.direct_url}/api/v1/health").status_code == 200
            except httpx.TransportError:
                return False

    def stop_server(self) -> None:
        """Stop as a container does. Uvicorn finishes the requests, then ends by the signal."""
        self.server.send_signal(signal.SIGTERM)
        assert self.server.wait(timeout=15) in (0, -signal.SIGTERM)

    def start_server(self) -> None:
        self.server = self.start()
        wait_until(self.is_ready)

    def new_project(self) -> Project:
        project, key = uuid.uuid4(), new_api_key()
        _sql(
            self.database_url,
            "INSERT INTO projects (id, workspace_id, name, slug) "
            "VALUES ($1, '00000000-0000-7000-8000-000000000001', 'p', $2)",
            project,
            project.hex,
        )
        _sql(
            self.database_url,
            "INSERT INTO api_keys (id, project_id, name, prefix, secret_hash) "
            "VALUES (gen_random_uuid(), $1, 'k', $2, $3)",
            project,
            key.prefix,
            hash_token(key.secret),
        )
        return Project(project, key.secret, self.database_url)


def _sql(url: str, statement: str, *values: object) -> list[tuple[Any, ...]]:
    async def run() -> list[tuple[Any, ...]]:
        connection = await asyncpg.connect(url)
        try:
            return [tuple(row) for row in await connection.fetch(statement, *values)]
        finally:
            await connection.close()

    return asyncio.run(run())


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


@pytest.fixture(scope="session")
def _platform() -> Iterator[Platform]:
    if DATABASE_URL not in os.environ:
        pytest.skip(f"{DATABASE_URL} is not set")
    server_url = os.environ[DATABASE_URL].replace("+asyncpg", "")
    parts = urlsplit(server_url)
    name = f"qorvexa_test_{uuid.uuid4().hex[:12]}"
    _sql(server_url, f'CREATE DATABASE "{name}"')
    network, database = None, Link((parts.hostname or "localhost", parts.port or 5432))
    port = _free_port()
    login = f"{parts.username}:{parts.password}"
    environment = {
        **os.environ,
        "QORVEXA_DATABASE_URL": f"postgresql+asyncpg://{login}@127.0.0.1:{database.port}/{name}",
        "QORVEXA_LOG_LEVEL": "ERROR",
    }

    def start() -> subprocess.Popen[bytes]:
        command = ["-m", "uvicorn", "--factory", "app.main:create_app", "--port", str(port)]
        return subprocess.Popen([sys.executable, *command], cwd=BACKEND, env=environment)

    platform = None
    try:
        migrate = [sys.executable, "-m", "alembic", "upgrade", "head"]
        subprocess.run(migrate, cwd=BACKEND, env=environment, check=True, capture_output=True)
        network = Link(("127.0.0.1", port))
        url = parts._replace(path=f"/{name}").geturl()
        platform = Platform(network, database, f"http://127.0.0.1:{port}", url, start(), start)
        wait_until(platform.is_ready)
        yield platform
    finally:
        if platform is not None:
            platform.server.kill()
            platform.server.wait()
        if network is not None:
            network.close()
        database.close()
        _sql(server_url, f'DROP DATABASE "{name}" WITH (FORCE)')


@pytest.fixture
def platform(_platform: Platform) -> Iterator[Platform]:
    """The platform, working again after each test."""
    yield _platform
    _platform.network.set(State.UP)
    _platform.database.set(State.UP)
    if _platform.server.poll() is not None:
        _platform.start_server()
    wait_until(_platform.is_ready)


@pytest.fixture
def project(platform: Platform) -> Project:
    return platform.new_project()
