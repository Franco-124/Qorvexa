"""Retry schedule for batch delivery: exponential backoff with full jitter (ADR 0009).

The wait before retry ``n`` (counting from 0) is a uniform draw from
``[0, min(max_delay, base_delay * 2**n)]``. A ``Retry-After`` sent by the backend is honored as a
minimum wait, capped at ``max_retry_after`` so a misbehaving server cannot park the worker.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

_MAX_EXPONENT = 32  # 2**32 * base_delay already exceeds any sensible max_delay


@dataclass(frozen=True)
class RetryPolicy:
    """How often and how long to wait before resending a batch."""

    max_retries: int
    base_delay: float = 0.5
    max_delay: float = 30.0
    max_retry_after: float = 60.0

    def delay(
        self,
        attempt: int,
        retry_after: float | None = None,
        *,
        rand: Callable[[], float] = random.random,
    ) -> float:
        """Seconds to wait after failed attempt number ``attempt`` (0 is the first send)."""
        window = min(self.max_delay, self.base_delay * 2.0 ** min(attempt, _MAX_EXPONENT))
        backoff = rand() * window
        if retry_after is None:
            return backoff
        return max(backoff, min(retry_after, self.max_retry_after))
