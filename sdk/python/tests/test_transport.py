"""Background transport: bounded queue, batching, flush, close, atexit, fork (ADR 0009)."""

import atexit
import logging
import threading
import time
from collections.abc import Callable, Sequence

import pytest

from qorvexa.records import Record
from qorvexa.sender import Delivery, SendResult
from qorvexa.transport import Transport


class FakeSender:
    """Records each batch; ``gate`` can hold the worker inside ``send``."""

    def __init__(self, gate: threading.Event | None = None) -> None:
        self.batches: list[list[Record]] = []
        self.entered = threading.Event()
        self.closed = False
        self._gate = gate
        self.failures: list[Exception] = []  # raised by the next send() calls

    def send(self, records: Sequence[Record]) -> SendResult:
        self.entered.set()
        if self._gate is not None:
            self._gate.wait(5)
        if self.failures:
            raise self.failures.pop()
        self.batches.append(list(records))
        return SendResult(Delivery.SENT)

    def close(self) -> None:
        self.closed = True

    def sent(self) -> list[Record]:
        return [record for batch in self.batches for record in batch]


def _transport(
    sender: FakeSender,
    *,
    batch_size: int = 100,
    flush_interval: float = 60.0,
    max_queue_size: int = 100,
    factory: Callable[[], FakeSender] | None = None,
) -> Transport:
    return Transport(
        factory or (lambda: sender),
        batch_size=batch_size,
        flush_interval=flush_interval,
        max_queue_size=max_queue_size,
    )


def _record(n: int) -> Record:
    return {"event_type": "event", "event_id": f"e{n}"}


def test_flush_sends_queued_records_in_batches_of_batch_size() -> None:
    sender = FakeSender()
    transport = _transport(sender, batch_size=2)

    for n in range(5):
        transport.enqueue(_record(n))

    assert transport.flush(timeout=2) is True
    assert [len(batch) for batch in sender.batches] == [2, 2, 1]
    assert sender.sent() == [_record(n) for n in range(5)]
    transport.close()


def test_partial_batch_is_sent_after_flush_interval_without_flush() -> None:
    sender = FakeSender()
    transport = _transport(sender, flush_interval=0.05)

    transport.enqueue(_record(1))

    assert sender.entered.wait(2)
    transport.close()
    assert sender.sent() == [_record(1)]


def test_queue_overflow_drops_new_records_and_warns_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    gate = threading.Event()
    sender = FakeSender(gate)
    transport = _transport(sender, batch_size=1, max_queue_size=2)
    transport.enqueue(_record(1))
    assert sender.entered.wait(2)  # the worker holds record 1 inside send()

    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        for n in range(2, 6):
            transport.enqueue(_record(n))

    assert transport.dropped_queue_full == 2
    assert len([r for r in caplog.records if "queue is full" in r.getMessage()]) == 1
    gate.set()
    assert transport.flush(timeout=2) is True
    assert sender.sent() == [_record(1), _record(2), _record(3)]
    transport.close()


def test_flush_returns_false_when_timeout_expires() -> None:
    gate = threading.Event()
    sender = FakeSender(gate)
    transport = _transport(sender)
    transport.enqueue(_record(1))

    assert transport.flush(timeout=0.05) is False

    gate.set()
    assert transport.flush(timeout=2) is True
    transport.close()


def test_nothing_queued_flush_is_immediate_and_starts_no_thread() -> None:
    threads_before = threading.active_count()
    transport = _transport(FakeSender())

    assert transport.flush(timeout=0) is True
    assert threading.active_count() == threads_before


def test_close_sends_pending_records_stops_worker_and_ignores_later_records() -> None:
    sender = FakeSender()
    threads_before = threading.active_count()
    transport = _transport(sender)
    transport.enqueue(_record(1))

    transport.close(timeout=2)
    transport.close(timeout=2)
    transport.enqueue(_record(2))

    assert sender.sent() == [_record(1)]
    assert sender.closed is True
    assert threading.active_count() == threads_before


def test_close_gives_up_after_timeout_and_warns(caplog: pytest.LogCaptureFixture) -> None:
    gate = threading.Event()
    transport = _transport(FakeSender(gate))
    transport.enqueue(_record(1))

    started = time.monotonic()
    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        transport.close(timeout=0.05)

    assert time.monotonic() - started < 1
    assert "1 record" in caplog.text
    gate.set()


def test_sender_exception_drops_that_batch_and_worker_keeps_running() -> None:
    sender = FakeSender()
    sender.failures.append(RuntimeError("boom"))
    transport = _transport(sender, batch_size=1)

    transport.enqueue(_record(1))
    transport.enqueue(_record(2))

    assert transport.flush(timeout=2) is True
    assert sender.sent() == [_record(2)]
    transport.close()


def test_after_fork_child_discards_parent_queue_and_starts_a_fresh_worker() -> None:
    gate = threading.Event()
    senders = [FakeSender(gate), FakeSender()]
    transport = _transport(senders[0], factory=lambda: senders.pop(0))
    transport.enqueue(_record(1))
    transport.enqueue(_record(2))

    transport._after_fork_in_child()  # what os.register_at_fork runs in the child
    child_sender = senders[0]
    transport.enqueue(_record(3))

    assert transport.flush(timeout=2) is True
    assert child_sender.sent() == [_record(3)]
    gate.set()
    transport.close()


def test_registers_an_atexit_close_and_removes_it_on_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registered: list[Callable[[], None]] = []
    monkeypatch.setattr(atexit, "register", registered.append)
    monkeypatch.setattr(atexit, "unregister", registered.remove)
    sender = FakeSender()
    transport = _transport(sender)
    transport.enqueue(_record(1))

    assert len(registered) == 1
    registered[0]()  # interpreter exit

    assert sender.sent() == [_record(1)]
    assert registered == []
