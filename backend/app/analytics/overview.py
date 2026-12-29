"""The first page of the dashboard: totals, a time series, distributions and recent traces."""

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.analytics.intervals import ORIGIN, STEPS, Interval, buckets, choose
from app.analytics.schemas import Latency, rate, to_cost, to_latency, to_tokens
from app.analytics.series import filled
from app.analytics.series_schemas import SeriesRange
from app.core.database import SessionFactory, limited_transaction
from app.core.query import Filters, TimeRange
from app.core.timestamps import UtcTimestamp
from app.core.totals import Cost, Money, Tokens
from app.tracing.aggregates import CallTotals, call_series, call_totals, count_traces
from app.tracing.schemas import TraceSummary
from app.tracing.service import list_traces

RECENT_TRACES = 10


class OverviewTotals(BaseModel):
    cost: Cost
    tokens: Tokens
    requests: int
    traces: int
    latency_ms: Latency
    error_rate: float | None


class OverviewPoint(BaseModel):
    """``tokens`` adds input and output. ``None`` when no call reported them."""

    t: UtcTimestamp
    cost: Money | None
    tokens: int | None
    requests: int
    errors: int


class ProviderShare(BaseModel):
    provider: str
    requests: int
    cost: Money | None


class ModelShare(ProviderShare):
    model: str


class Overview(BaseModel):
    range: SeriesRange
    totals: OverviewTotals
    series: list[OverviewPoint]
    by_provider: list[ProviderShare]
    by_model: list[ModelShare]
    recent_traces: list[TraceSummary]


def _point(time: datetime, calls: CallTotals) -> OverviewPoint:
    tokens = to_tokens(calls)
    known = [value for value in (tokens.input, tokens.output) if value is not None]
    return OverviewPoint(
        t=time,
        cost=to_cost(calls).amount,
        tokens=sum(known) if known else None,
        requests=calls.requests,
        errors=calls.errors,
    )


def _totals(calls: CallTotals, traces: int) -> OverviewTotals:
    return OverviewTotals(
        cost=to_cost(calls),
        tokens=to_tokens(calls),
        requests=calls.requests,
        traces=traces,
        latency_ms=to_latency(calls),
        error_rate=rate(calls.errors, calls.requests),
    )


async def overview(
    factory: SessionFactory,
    timeout_seconds: float,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    requested: Interval | None,
) -> Overview:
    interval = choose(period, requested)
    async with limited_transaction(factory, timeout_seconds) as session:
        (total,) = await call_totals(session, project_id, period, filters, latency=True)
        points = await call_series(session, project_id, period, filters, STEPS[interval], ORIGIN)
        providers = await call_totals(session, project_id, period, filters, ("provider",))
        models = await call_totals(session, project_id, period, filters, ("provider", "model"))
        traces = await count_traces(session, project_id, period, filters)
    recent = await list_traces(
        factory, project_id, period, filters, "-start_time", None, RECENT_TRACES
    )
    return Overview(
        range=SeriesRange.of(period, interval),
        totals=_totals(total, traces),
        series=filled(buckets(period, interval), dict(points), _point),
        by_provider=[
            ProviderShare(provider=str(row.group[0]), requests=row.requests, cost=row.cost)
            for row in providers
        ],
        by_model=[
            ModelShare(
                provider=str(row.group[0]),
                model=str(row.group[1]),
                requests=row.requests,
                cost=row.cost,
            )
            for row in models
        ],
        recent_traces=recent.data,
    )
