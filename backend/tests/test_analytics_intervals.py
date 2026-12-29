"""Buckets of the time series."""

from datetime import UTC, datetime, timedelta

import pytest

from app.analytics.intervals import Interval, buckets, choose
from app.core.errors import ApiError
from app.core.query import TimeRange

NOON = datetime(2026, 12, 15, 12, tzinfo=UTC)


def _last(**length: float) -> TimeRange:
    return TimeRange(NOON - timedelta(**length), NOON)


@pytest.mark.parametrize(
    ("period", "interval", "points"),
    [
        (_last(minutes=1), "1m", 1),
        (_last(hours=1), "1m", 60),
        (_last(hours=24), "30m", 48),
        (_last(days=7), "3h", 56),
        (_last(days=30), "12h", 60),
    ],
)
def test_the_default_gives_at_most_sixty_points(
    period: TimeRange, interval: Interval, points: int
) -> None:
    assert choose(period, None) == interval
    assert len(buckets(period, interval)) == points


def test_the_longest_range_uses_days_that_start_at_midnight_utc() -> None:
    period = _last(days=90)
    times = buckets(period, choose(period, None))

    assert times[0] == datetime(2026, 9, 16, tzinfo=UTC)
    assert times[-1] == datetime(2026, 12, 15, tzinfo=UTC)


def test_the_end_of_the_range_is_not_a_bucket() -> None:
    period = TimeRange(NOON + timedelta(minutes=7), NOON + timedelta(minutes=15))

    assert buckets(period, "5m") == [NOON + timedelta(minutes=5), NOON + timedelta(minutes=10)]


def test_too_many_points_are_refused() -> None:
    assert choose(_last(hours=25), "1m") == "1m"
    with pytest.raises(ApiError) as caught:
        choose(_last(hours=26), "1m")
    assert caught.value.details[0].field == "interval"
