"""In-process token buckets that limit ingestion requests per API key.

One backend process serves the API, so memory is enough; no shared store is needed.
"""

import math
import time
from collections.abc import Callable, Hashable

_BURST_SECONDS = 2


class TokenBuckets:
    """``rate`` requests per second and key, with bursts of twice as many.

    Use it with verified keys only: it keeps one small entry per key.
    """

    def __init__(self, rate: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._rate = rate
        self._capacity = float(rate * _BURST_SECONDS)
        self._clock = clock
        self._buckets: dict[Hashable, tuple[float, float]] = {}  # tokens left, and when

    def take(self, key: Hashable) -> int | None:
        """Take a token. Return ``None``, or the seconds to wait when there is none."""
        now = self._clock()
        tokens, updated = self._buckets.get(key, (self._capacity, now))
        tokens = min(self._capacity, tokens + (now - updated) * self._rate)
        allowed = tokens >= 1
        self._buckets[key] = (tokens - 1 if allowed else tokens, now)
        return None if allowed else math.ceil((1 - tokens) / self._rate)
