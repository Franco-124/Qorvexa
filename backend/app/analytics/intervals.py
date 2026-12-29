"""Buckets of the time series. They start at multiples of the interval in UTC."""

from datetime import UTC, datetime, timedelta
from typing import Literal

from app.core.errors import ApiError, ErrorCode, ErrorDetail
from app.core.query import TimeRange

Interval = Literal["1m", "5m", "15m", "30m", "1h", "3h", "6h", "12h", "1d"]
STEPS: dict[Interval, timedelta] = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "30m": timedelta(minutes=30),
    "1h": timedelta(hours=1),
    "3h": timedelta(hours=3),
    "6h": timedelta(hours=6),
    "12h": timedelta(hours=12),
    "1d": timedelta(days=1),
}
ORIGIN = datetime(2000, 1, 1, tzinfo=UTC)
TARGET_POINTS = 60
MAX_POINTS = 1500


def choose(period: TimeRange, requested: Interval | None) -> Interval:
    """The requested interval, or the smallest one that gives at most ``TARGET_POINTS`` points."""
    length = period.end - period.start
    if requested is None:
        return next((name for name, step in STEPS.items() if length / step <= TARGET_POINTS), "1d")
    if length / STEPS[requested] > MAX_POINTS:
        details = [ErrorDetail(field="interval", issue="too short for the time range")]
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Request validation failed.", details)
    return requested


def buckets(period: TimeRange, interval: Interval) -> list[datetime]:
    """The start of every bucket of the range. The first one can be before the range."""
    step = STEPS[interval]
    first = period.start - (period.start - ORIGIN) % step
    return [first + index * step for index in range(-((first - period.end) // step))]
