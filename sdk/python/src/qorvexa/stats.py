"""Delivery counters exposed by ``Client.stats()`` (SDK_API §2, ADR 0009).

Every record handed to the transport ends in exactly one of ``sent``, ``rejected``,
``dropped_after_retries`` or ``dropped_queue_full``, or is still on its way.
"""

from __future__ import annotations

import dataclasses
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class ClientStats:
    """Record counts since the client was created (or since ``os.fork`` in a child process)."""

    queued: int = 0  # records accepted into the queue
    sent: int = 0  # records the backend stored (duplicates included)
    dropped_queue_full: int = 0  # records refused because the queue was full
    dropped_after_retries: int = 0  # records lost after the last retry, or on close
    rejected: int = 0  # records the backend refused (4xx or per-record validation)


class Counters:
    """Thread-safe accumulator behind :class:`ClientStats`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stats = ClientStats()

    def add(self, **increments: int) -> None:
        """Add to one or more counters, e.g. ``add(sent=9, rejected=1)``."""
        with self._lock:
            changed = {name: getattr(self._stats, name) + n for name, n in increments.items()}
            self._stats = dataclasses.replace(self._stats, **changed)

    def snapshot(self) -> ClientStats:
        with self._lock:
            return self._stats
