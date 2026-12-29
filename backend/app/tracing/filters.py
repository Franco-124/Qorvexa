"""SQL conditions for the time range and the common filters (API_CONTRACTS §1.4).

Both functions limit the rows to one project, so a query that uses them is isolated.
"""

import uuid

from sqlalchemy import ColumnElement, exists
from sqlalchemy.orm import InstrumentedAttribute

from app.core.query import Filters, TimeRange
from app.tracing.models import SpanRow, TraceRow

Conditions = list[ColumnElement[bool]]
Column = InstrumentedAttribute[str] | InstrumentedAttribute[str | None]


def _equal(*pairs: tuple[Column, str | None]) -> Conditions:
    return [column == value for column, value in pairs if value is not None]


def _own_values(row: type[TraceRow] | type[SpanRow], filters: Filters) -> Conditions:
    return _equal(
        (row.agent_name, filters.agent),
        (row.workflow_name, filters.workflow),
        (row.environment, filters.environment),
        (row.status, filters.status),
    )


def _call(filters: Filters) -> Conditions:
    return _equal((SpanRow.provider, filters.provider), (SpanRow.model, filters.model))


def _metadata(filters: Filters) -> Conditions:
    if not filters.metadata:
        return []
    return [SpanRow.span_metadata.contains(dict(filters.metadata))]


def _in_range(
    row: type[TraceRow] | type[SpanRow], project_id: uuid.UUID, period: TimeRange
) -> Conditions:
    return [
        row.project_id == project_id,
        row.start_time >= period.start,
        row.start_time < period.end,
    ]


def _has_span(conditions: Conditions) -> Conditions:
    if not conditions:
        return []
    return [
        exists().where(
            SpanRow.project_id == TraceRow.project_id,
            SpanRow.trace_id == TraceRow.trace_id,
            *conditions,
        )
    ]


def trace_conditions(project_id: uuid.UUID, period: TimeRange, filters: Filters) -> Conditions:
    """Traces of the project. Agent, workflow, environment and status are those of the trace;
    one LLM call must have the provider and model, and one span, every metadata pair."""
    return [
        *_in_range(TraceRow, project_id, period),
        *_own_values(TraceRow, filters),
        *_has_span(_call(filters)),
        *_has_span(_metadata(filters)),
    ]


def span_conditions(project_id: uuid.UUID, period: TimeRange, filters: Filters) -> Conditions:
    """Spans of the project whose own values match every filter."""
    return [
        *_in_range(SpanRow, project_id, period),
        *_own_values(SpanRow, filters),
        *_call(filters),
        *_metadata(filters),
    ]
