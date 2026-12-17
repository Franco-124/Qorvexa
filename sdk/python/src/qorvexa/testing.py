"""Test helpers for applications instrumented with Qorvexa (``docs/SDK_API.md`` §9)."""

from __future__ import annotations

import threading

from qorvexa.client import Client
from qorvexa.records import Record
from qorvexa.transport import Transport

_PLACEHOLDER_API_KEY = "qvx_recording"  # never sent: this client has no transport


class RecordingClient(Client):
    """A :class:`~qorvexa.Client` that keeps wire records in memory instead of sending them.

    It needs no API key, starts no thread, opens no connection and ignores ``QORVEXA_*``
    environment variables for ``enabled``. ``records`` holds span and event records in the
    order they finished, exactly as they would be sent (``docs/EVENT_SCHEMA.md``).
    """

    def __init__(
        self,
        *,
        enabled: bool = True,
        environment: str | None = None,
        capture_content: bool = False,
    ) -> None:
        self.records: list[Record] = []
        self._records_lock = threading.Lock()
        super().__init__(
            api_key=_PLACEHOLDER_API_KEY,
            enabled=enabled,
            environment=environment,
            capture_content=capture_content,
        )

    def clear(self) -> None:
        """Forget every recorded record."""
        with self._records_lock:
            self.records.clear()

    def _start_transport(self) -> Transport | None:
        return None

    def _emit(self, record: Record) -> None:
        with self._records_lock:
            self.records.append(record)
