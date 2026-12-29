"""A TCP link that a test can break: SDK to backend, or backend to PostgreSQL."""

import socket
import threading
from contextlib import suppress
from enum import Enum

_CHUNK = 65536


class State(Enum):
    UP = "up"
    REFUSED = "refused"  # connections close at once, as when the process is not there
    SILENT = "silent"  # connections open and nothing answers
    ANSWERS_LOST = "answers lost"  # requests arrive; their answers do not come back


class Link:
    """Forwards ``port`` to ``target``. Changing the state also breaks the open connections."""

    def __init__(self, target: tuple[str, int]) -> None:
        self._target = target
        self._state = State.UP
        self._open: set[socket.socket] = set()
        self._lock = threading.Lock()
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port: int = self._listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def set(self, state: State) -> None:
        """Move to ``state``. Going silent keeps the open connections, without answers."""
        with self._lock:
            self._state = state
            connections = set() if state is State.SILENT else set(self._open)
        for connection in connections:
            _close(connection)

    def close(self) -> None:
        self.set(State.REFUSED)
        self._listener.close()

    def _accept(self) -> None:
        while True:
            try:
                client, _ = self._listener.accept()
            except OSError:  # the listener was closed
                return
            if self._state is State.REFUSED:
                client.close()
                continue
            try:
                server = socket.create_connection(self._target)
            except OSError:
                client.close()
                continue
            with self._lock:
                self._open |= {client, server}
            for source, sink, answers in ((client, server, False), (server, client, True)):
                threading.Thread(
                    target=self._forward, args=(source, sink, answers), daemon=True
                ).start()

    def _forward(self, source: socket.socket, sink: socket.socket, answers: bool) -> None:
        with suppress(OSError):
            while data := source.recv(_CHUNK):
                if self._state is State.SILENT:
                    continue
                if answers and self._state is State.ANSWERS_LOST:
                    break
                sink.sendall(data)
        with self._lock:
            self._open -= {source, sink}
        _close(source)
        _close(sink)


def _close(connection: socket.socket) -> None:
    with suppress(OSError):
        connection.shutdown(socket.SHUT_RDWR)  # wakes up the thread that reads it
    connection.close()
