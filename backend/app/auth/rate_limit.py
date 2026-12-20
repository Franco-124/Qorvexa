"""In-process sliding-window limiter for login attempts (API_CONTRACTS §3).

One backend process serves the API, so memory is enough; no shared store is needed.
"""

import math
import time
from collections import deque
from collections.abc import Callable, Iterable


class SlidingWindowLimiter:
    """At most ``limit`` accepted attempts per key in any ``window_seconds`` interval."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._max_keys = max_keys
        self._attempts: dict[str, deque[float]] = {}

    def hit(self, key: str) -> int | None:
        """Record an attempt for ``key``. Return ``None``, or the seconds to wait when limited."""
        return self.hit_all([key])

    def hit_all(self, keys: Iterable[str]) -> int | None:
        """Record one attempt on every key, or on none when any of them is limited."""
        now = self._clock()
        windows = [self._window_for(key, now) for key in keys]
        waits = [self._wait(window, now) for window in windows]
        limited = [wait for wait in waits if wait is not None]
        if limited:
            return max(limited)
        for window in windows:
            window.append(now)
        return None

    def tracked_keys(self) -> int:
        return len(self._attempts)

    def _window_for(self, key: str, now: float) -> deque[float]:
        if key not in self._attempts and len(self._attempts) >= self._max_keys:
            self._forget_idle(now)
        window = self._attempts.setdefault(key, deque())
        while window and window[0] <= now - self._window:
            window.popleft()
        return window

    def _wait(self, window: deque[float], now: float) -> int | None:
        if len(window) < self._limit:
            return None
        return max(1, math.ceil(window[0] + self._window - now))

    def _forget_idle(self, now: float) -> None:
        idle = [
            key
            for key, window in self._attempts.items()
            if not window or window[-1] <= now - self._window
        ]
        for key in idle:
            del self._attempts[key]
