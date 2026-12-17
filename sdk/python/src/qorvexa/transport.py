"""Background delivery: bounded queue, one daemon worker, batching, flush and close (ADR 0009).

Application threads only call :meth:`Transport.enqueue`, a non-blocking put that drops the new
record when the queue is full. One daemon thread, started on the first record, drains the queue
into batches of up to ``batch_size`` records, sent when the batch is full, ``flush_interval``
seconds after its first record, or at once while ``flush()`` or ``close()`` is waiting.

All mutable state lives in a :class:`_Channel`. After ``os.fork`` the child gets a fresh channel
(the parent keeps sending its own records) and starts its own worker on its first record.
Retries arrive in P1-7: for now a batch that is not sent is dropped after the sender logs why.
"""

from __future__ import annotations

import atexit
import contextlib
import functools
import logging
import os
import queue
import threading
import time
import weakref
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from qorvexa.records import Record
from qorvexa.sender import SendResult

logger = logging.getLogger("qorvexa")

EXIT_TIMEOUT = 5.0
_WARN_INTERVAL = 60.0
_WAKE: Record = {}  # identity-checked sentinel that wakes the worker; never sent


class BatchSender(Protocol):
    def send(self, records: Sequence[Record]) -> SendResult: ...

    def close(self) -> None: ...


@dataclass
class _Channel:
    """One generation of transport state, owned by at most one worker thread."""

    queue: queue.Queue[Record]
    lock: threading.Lock = field(default_factory=threading.Lock)
    pending: int = 0  # enqueued records not yet sent or dropped by the worker
    flush_waiters: int = 0
    stopping: bool = False
    thread: threading.Thread | None = None
    idle: threading.Condition = field(init=False)

    def __post_init__(self) -> None:
        self.idle = threading.Condition(self.lock)

    def wake(self) -> None:
        """Unblock the worker. A full queue needs no wake-up: the worker is never idle then."""
        with contextlib.suppress(queue.Full):
            self.queue.put_nowait(_WAKE)


class Transport:
    """Queues wire records and delivers them from a background thread. Never raises."""

    def __init__(
        self,
        sender_factory: Callable[[], BatchSender],
        *,
        batch_size: int,
        flush_interval: float,
        max_queue_size: int,
    ) -> None:
        self._sender_factory = sender_factory
        self._batch_size = batch_size
        self._flush_interval = flush_interval
        self._max_queue_size = max_queue_size
        self._channel = self._new_channel()
        self._closed = False
        self._last_overflow_warning: float | None = None
        self.dropped_queue_full = 0
        reference = weakref.ref(self)
        self._atexit_hook = functools.partial(_close_at_exit, reference)
        atexit.register(self._atexit_hook)
        if hasattr(os, "register_at_fork"):
            os.register_at_fork(after_in_child=functools.partial(_reset_in_child, reference))

    def enqueue(self, record: Record) -> None:
        """Queue one record without blocking; drop it if the queue is full or after close."""
        channel = self._channel
        with channel.lock:
            if self._closed:
                logger.debug("Qorvexa dropped a record: the client is closed")
                return
            try:
                channel.queue.put_nowait(record)
            except queue.Full:
                warn = self._count_overflow()
            else:
                channel.pending += 1
                self._ensure_worker(channel)
                return
        if warn:
            logger.warning(
                "Qorvexa queue is full (max_queue_size=%d); dropping new records",
                self._max_queue_size,
            )

    def flush(self, timeout: float) -> bool:
        """Wait until every queued record was sent or dropped; ``False`` if ``timeout`` expires."""
        channel = self._channel
        deadline = time.monotonic() + timeout
        with channel.lock:
            if channel.pending == 0:
                return True
            channel.flush_waiters += 1
        channel.wake()
        try:
            with channel.lock:
                while channel.pending:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return False
                    channel.idle.wait(remaining)
                return True
        finally:
            with channel.lock:
                channel.flush_waiters -= 1

    def close(self, timeout: float = EXIT_TIMEOUT) -> None:
        """Flush, then stop the worker. Records still queued after ``timeout`` may be lost."""
        if self._closed:
            return
        self._closed = True
        atexit.unregister(self._atexit_hook)
        deadline = time.monotonic() + timeout
        channel = self._channel
        if not self.flush(timeout):
            logger.warning("Qorvexa closed with %d record(s) not yet sent", channel.pending)
        with channel.lock:
            channel.stopping = True
            thread = channel.thread
        channel.wake()
        if thread is not None:
            thread.join(max(0.0, deadline - time.monotonic()))

    def _after_fork_in_child(self) -> None:
        """Forget the parent's queue and worker; the child starts its own on its first record."""
        self._channel = self._new_channel()

    def _new_channel(self) -> _Channel:
        return _Channel(queue.Queue(maxsize=self._max_queue_size))

    def _count_overflow(self) -> bool:
        """Count a dropped record; return whether to warn (at most once per minute)."""
        self.dropped_queue_full += 1
        now = time.monotonic()
        last = self._last_overflow_warning
        if last is not None and now - last < _WARN_INTERVAL:
            return False
        self._last_overflow_warning = now
        return True

    def _ensure_worker(self, channel: _Channel) -> None:
        if channel.thread is None or not channel.thread.is_alive():
            channel.thread = threading.Thread(
                target=_Worker(
                    channel, self._sender_factory, self._batch_size, self._flush_interval
                ).run,
                name="qorvexa-transport",
                daemon=True,
            )
            channel.thread.start()


class _Worker:
    """The loop run by the daemon thread: collect a batch, send it, repeat until stopped."""

    def __init__(
        self,
        channel: _Channel,
        sender_factory: Callable[[], BatchSender],
        batch_size: int,
        flush_interval: float,
    ) -> None:
        self._channel = channel
        self._sender_factory = sender_factory
        self._batch_size = batch_size
        self._flush_interval = flush_interval

    def run(self) -> None:
        sender: BatchSender | None = None
        try:
            sender = self._sender_factory()
            while True:
                records = self._collect()
                if records:
                    self._deliver(sender, records)
                elif self._channel.stopping:
                    return
        except Exception:  # never let the worker die with an unhandled traceback
            logger.warning("Qorvexa transport worker stopped after an internal error")
        finally:
            if sender is not None:
                _close_quietly(sender)

    def _collect(self) -> list[Record]:
        """Take up to ``batch_size`` records, waiting at most ``flush_interval`` after the first."""
        channel = self._channel
        records: list[Record] = []
        deadline: float | None = None
        while len(records) < self._batch_size:
            urgent = channel.stopping or channel.flush_waiters > 0
            if urgent and (records or channel.stopping):
                block, timeout = False, None
            elif deadline is None:
                block, timeout = True, None
            else:
                timeout = deadline - time.monotonic()
                if timeout <= 0:
                    break
                block = True
            try:
                record = channel.queue.get(block, timeout)
            except queue.Empty:
                break
            if record is _WAKE:
                continue
            records.append(record)
            if deadline is None:
                deadline = time.monotonic() + self._flush_interval
        return records

    def _deliver(self, sender: BatchSender, records: list[Record]) -> None:
        try:
            sender.send(records)
        except Exception:
            logger.warning("Qorvexa dropped a batch of %d records: send failed", len(records))
        channel = self._channel
        with channel.lock:
            channel.pending -= len(records)
            channel.idle.notify_all()


def _close_quietly(sender: BatchSender) -> None:
    try:
        sender.close()
    except Exception:
        logger.debug("Qorvexa could not close the HTTP sender")


def _close_at_exit(reference: weakref.ref[Transport]) -> None:
    transport = reference()
    if transport is not None:
        transport.close(EXIT_TIMEOUT)


def _reset_in_child(reference: weakref.ref[Transport]) -> None:
    transport = reference()
    if transport is not None:
        transport._after_fork_in_child()
