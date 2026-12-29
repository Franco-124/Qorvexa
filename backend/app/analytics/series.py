"""Time series of the LLM calls of one project."""

import uuid
from collections.abc import Callable
from datetime import datetime

from app.analytics.intervals import ORIGIN, STEPS, Interval, buckets, choose
from app.analytics.schemas import rate, to_latency
from app.analytics.series_schemas import (
    ErrorPoint,
    ErrorSeries,
    ErrorType,
    LatencyPoint,
    LatencySeries,
    SeriesRange,
)
from app.core.database import SessionFactory, limited_transaction
from app.core.query import Filters, TimeRange
from app.tracing.aggregates import CallTotals, call_series, error_types

Points = dict[datetime, CallTotals]


def _filled[Point](
    times: list[datetime], points: Points, build: Callable[[datetime, CallTotals], Point]
) -> list[Point]:
    return [build(time, points.get(time) or CallTotals.empty()) for time in times]


def _latency_point(time: datetime, calls: CallTotals) -> LatencyPoint:
    return LatencyPoint(t=time, requests=calls.requests, **to_latency(calls).model_dump())


def _error_point(time: datetime, calls: CallTotals) -> ErrorPoint:
    error_rate = rate(calls.errors, calls.requests)
    return ErrorPoint(t=time, requests=calls.requests, errors=calls.errors, error_rate=error_rate)


async def latency(
    factory: SessionFactory,
    timeout_seconds: float,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    requested: Interval | None,
) -> LatencySeries:
    interval = choose(period, requested)
    async with limited_transaction(factory, timeout_seconds) as session:
        rows = await call_series(session, project_id, period, filters, STEPS[interval], ORIGIN)
    series = _filled(buckets(period, interval), dict(rows), _latency_point)
    return LatencySeries(range=SeriesRange.of(period, interval), series=series)


async def errors(
    factory: SessionFactory,
    timeout_seconds: float,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    requested: Interval | None,
) -> ErrorSeries:
    interval = choose(period, requested)
    async with limited_transaction(factory, timeout_seconds) as session:
        rows = await call_series(session, project_id, period, filters, STEPS[interval], ORIGIN)
        types = await error_types(session, project_id, period, filters)
    return ErrorSeries(
        range=SeriesRange.of(period, interval),
        series=_filled(buckets(period, interval), dict(rows), _error_point),
        top_errors=[ErrorType(error_type=name, count=count) for name, count in types],
    )
