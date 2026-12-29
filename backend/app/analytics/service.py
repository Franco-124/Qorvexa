"""Analytics of one project (ADR 0010). The SQL over the telemetry tables is in ``app.tracing``."""

import uuid

from app.analytics.schemas import ModelList, to_model_row
from app.core.database import SessionFactory, limited_transaction
from app.core.query import Filters, TimeRange
from app.tracing.aggregates import call_totals


async def by_model(
    factory: SessionFactory,
    timeout_seconds: float,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
) -> ModelList:
    async with limited_transaction(factory, timeout_seconds) as session:
        rows = await call_totals(session, project_id, period, filters, ("provider", "model"))
    return ModelList(data=[to_model_row(row) for row in rows])
