"""Retry schedule: exponential backoff with full jitter and Retry-After (ADR 0009)."""

import pytest

from qorvexa.retry import RetryPolicy

POLICY = RetryPolicy(max_retries=5, base_delay=0.5, max_delay=4.0, max_retry_after=60.0)


@pytest.mark.parametrize(("attempt", "ceiling"), [(0, 0.5), (1, 1.0), (2, 2.0), (3, 4.0), (9, 4.0)])
def test_backoff_doubles_per_attempt_up_to_max_delay(attempt: int, ceiling: float) -> None:
    assert POLICY.delay(attempt, rand=lambda: 1.0) == ceiling


def test_full_jitter_scales_the_whole_window() -> None:
    assert POLICY.delay(2, rand=lambda: 0.25) == 0.5
    assert POLICY.delay(2, rand=lambda: 0.0) == 0.0


def test_huge_attempt_numbers_do_not_overflow() -> None:
    assert POLICY.delay(10_000, rand=lambda: 1.0) == 4.0


def test_retry_after_is_a_minimum_wait() -> None:
    assert POLICY.delay(0, retry_after=3.0, rand=lambda: 1.0) == 3.0
    assert POLICY.delay(3, retry_after=1.0, rand=lambda: 1.0) == 4.0


def test_retry_after_is_capped() -> None:
    assert POLICY.delay(0, retry_after=3600.0, rand=lambda: 0.0) == 60.0


def test_default_jitter_stays_inside_the_window() -> None:
    delays = [POLICY.delay(1) for _ in range(200)]

    assert all(0.0 <= d <= 1.0 for d in delays)
    assert len(set(delays)) > 1


def test_policy_without_retries_is_allowed() -> None:
    assert RetryPolicy(max_retries=0).max_retries == 0
