"""SDK overhead micro-benchmark: < 50 µs per span on the calling thread (ARCHITECTURE §8).

The measured path is the one an application pays for on every span: open it, make it current,
end it, build the wire record and hand it to the real transport's queue. Delivery runs on the
worker thread and is excluded. The best of several rounds is kept so scheduler noise on shared
CI runners does not decide the result.
"""

import time

from qorvexa import Client

TARGET_SECONDS_PER_SPAN = 50e-6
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
            started = time.perf_counter()
            for _ in range(SPANS_PER_ROUND):
                with client.span("step", "tool"):
                    pass
            rounds.append((time.perf_counter() - started) / SPANS_PER_ROUND)
    client.close(timeout=1)

    assert client.stats().dropped_queue_full == 0
    assert min(rounds) < TARGET_SECONDS_PER_SPAN, f"best round: {min(rounds) * 1e6:.1f} µs/span"
