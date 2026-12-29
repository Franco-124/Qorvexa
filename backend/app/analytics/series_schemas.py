"""Time series as the API shows them (API_CONTRACTS §8). A bucket without calls is included."""

from typing import Self

from pydantic import BaseModel, Field

from app.analytics.intervals import Interval
from app.analytics.schemas import Latency
from app.core.query import TimeRange
from app.core.timestamps import UtcTimestamp


class SeriesRange(BaseModel):
    start: UtcTimestamp = Field(serialization_alias="from")
    end: UtcTimestamp = Field(serialization_alias="to")
    interval: Interval

    @classmethod
    def of(cls, period: TimeRange, interval: Interval) -> Self:
        return cls(start=period.start, end=period.end, interval=interval)


class LatencyPoint(Latency):
    t: UtcTimestamp
    requests: int


class LatencySeries(BaseModel):
    range: SeriesRange
    series: list[LatencyPoint]


class ErrorPoint(BaseModel):
    t: UtcTimestamp
    requests: int
    errors: int
    error_rate: float | None


class ErrorType(BaseModel):
    error_type: str
    count: int


class ErrorSeries(BaseModel):
    range: SeriesRange
    series: list[ErrorPoint]
    top_errors: list[ErrorType]
