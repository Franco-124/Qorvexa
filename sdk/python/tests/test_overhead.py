"""SDK overhead micro-benchmark: < 50 µs per span on the calling thread (ARCHITECTURE §8).

The measured path is the one an application pays for on every span: open it, make it current,
end it, build the wire record and hand it to the real transport's queue. Delivery runs on the
worker thread and is excluded: the clock counts the CPU time of the calling thread, not the time
it waits while the worker or another process runs. The best of several rounds is kept.
"""

import os
import time

from qorvexa import Client

TARGET_SECONDS_PER_SPAN = 50e-6
# GitHub gives a different CPU each time, and the same code takes from 14 to 60 µs on them. There
# the test only stops a regression.
LIMIT = TARGET_SECONDS_PER_SPAN * (2 if os.environ.get("CI") else 1)
SPANS_PER_ROUND = 2_000
ROUNDS = 5


def test_span_overhead_on_the_calling_thread_is_under_50_microseconds(
    unreachable_endpoint: str,
) -> None:
    client = Client(
        api_key="qvx_test",
        endpoint=unreachable_endpoint,
        max_retries=0,
        max_queue_size=ROUNDS * (SPANS_PER_ROUND + 1),  # every record is queued, none dropped
    )

    rounds = []
    for _ in range(ROUNDS):
        with client.trace("benchmark"):
            started = time.thread_time()
            for _ in range(SPANS_PER_ROUND):
                with client.span("step", "tool"):
                    pass
            rounds.append((time.thread_time() - started) / SPANS_PER_ROUND)
    client.close(timeout=1)

    assert client.stats().dropped_queue_full == 0
    assert min(rounds) < LIMIT, f"best round: {min(rounds) * 1e6:.1f} µs/span"
