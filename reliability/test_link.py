"""The link itself: a test that breaks nothing would prove nothing."""

import socket
import threading
from collections.abc import Iterator

import pytest

from link import Link, State


@pytest.fixture
def link() -> Iterator[Link]:
    """A link to a server that answers what it receives."""
    server = socket.create_server(("127.0.0.1", 0))

    def answer(connection: socket.socket) -> None:
        with connection:
            while data := connection.recv(1024):
                connection.sendall(data)

    def serve() -> None:
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=answer, args=(connection,), daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    link = Link(server.getsockname())
    yield link
    link.close()
    server.close()


def _ask(connection: socket.socket) -> bytes:
    connection.settimeout(0.3)
    try:
        connection.sendall(b"hello")
        return connection.recv(1024)
    except ConnectionError:
        return b""


def _connect(link: Link) -> socket.socket:
    return socket.create_connection(("127.0.0.1", link.port))


def test_a_link_forwards_both_ways(link: Link) -> None:
    with _connect(link) as connection:
        assert _ask(connection) == b"hello"


@pytest.mark.parametrize("state", [State.REFUSED, State.ANSWERS_LOST])
def test_a_broken_link_closes_connections_until_it_is_up(link: Link, state: State) -> None:
    with _connect(link) as before:
        assert _ask(before) == b"hello"
        link.set(state)
        assert _ask(before) == b""
    with _connect(link) as during:
        assert _ask(during) == b""

    link.set(State.UP)

    with _connect(link) as after:
        assert _ask(after) == b"hello"


def test_a_silent_link_keeps_connections_without_answers(link: Link) -> None:
    with _connect(link) as connection:
        assert _ask(connection) == b"hello"
        link.set(State.SILENT)
        with pytest.raises(TimeoutError):
            _ask(connection)
