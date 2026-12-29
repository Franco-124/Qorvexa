"""Time series as the API shows them (API_CONTRACTS §8). A bucket without calls is included."""

from typing import Self

from pydantic import BaseModel, Field

from app.analytics.intervals import Interval
from app.analytics.schemas import Latency
from app.core.query import TimeRange
from app.core.timestamps import UtcTimestamp
from app.core.totals import Cost, Money


class SeriesRange(BaseModel):
    start: UtcTimestamp = Field(serialization_alias="from")
    end: UtcTimestamp = Field(serialization_alias="to")
    interval: Interval

    @classmethod
    def of(cls, period: TimeRange, interval: Interval) -> Self:
        return cls(start=period.start, end=period.end, interval=interval)


class CostPoint(BaseModel):
    """``cost`` is the sum of the known costs, or ``None`` when no call has one."""

    t: UtcTimestamp
    cost: Money | None
    unavailable_count: int


class CostGroup(BaseModel):
    group: str | None
    total: Cost
    series: list[CostPoint]


class CostSeries(BaseModel):
    range: SeriesRange
    groups: list[CostGroup]
    omitted_groups: int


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
