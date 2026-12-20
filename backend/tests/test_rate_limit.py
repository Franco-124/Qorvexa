from app.auth.rate_limit import SlidingWindowLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


def test_allows_up_to_the_limit_then_reports_retry_after() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60, clock=clock)

    assert limiter.hit("ip:1") is None
    clock.now += 10
    assert limiter.hit("ip:1") is None
    clock.now += 5
    assert limiter.hit("ip:1") == 45


def test_attempts_leave_the_window_after_it_passes() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.hit("ip:1")

    clock.now += 60

    assert limiter.hit("ip:1") is None


def test_rejected_attempts_are_not_counted() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.hit("ip:1")
    for _ in range(10):
        limiter.hit("ip:1")

    clock.now += 60

    assert limiter.hit("ip:1") is None


def test_keys_are_independent() -> None:
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=FakeClock())
    limiter.hit("ip:1")

    assert limiter.hit("ip:2") is None


def test_check_all_records_nothing_when_one_key_is_limited() -> None:
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=FakeClock())
    limiter.hit("email:a")

    assert limiter.hit_all(["ip:1", "email:a"]) == 60
    assert limiter.hit("ip:1") is None


def test_idle_keys_are_forgotten() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=clock, max_keys=2)
    limiter.hit("ip:1")
    limiter.hit("ip:2")
    clock.now += 61

    limiter.hit("ip:3")

    assert limiter.tracked_keys() == 1
