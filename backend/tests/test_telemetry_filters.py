"""SQL conditions that the traces and analytics endpoints share."""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.query import Filters, TimeRange
from app.tracing.filters import span_conditions, trace_conditions
from app.tracing.models import SpanRow, TraceRow
from tests.ingestion import sender, span

NOW = datetime.now(UTC)
# It ends late: the suite can take minutes between this import and the test.
HOUR = TimeRange(NOW - timedelta(hours=1), NOW + timedelta(hours=1))
ANY = Filters(None, None, None, None, None, None, {})


def _names(
    url: str, table: type[TraceRow] | type[SpanRow], conditions: Sequence[ColumnElement[bool]]
) -> set[str | None]:
    async def query() -> set[str | None]:
        engine = create_async_engine(url)
        async with engine.connect() as connection:
            names = set(await connection.scalars(select(table.name).where(*conditions)))
        await engine.dispose()
        return names

    return asyncio.run(query())


def _filters(**values: object) -> Filters:
    return Filters(**{**{name: getattr(ANY, name) for name in ANY.__slots__}, **values})


@pytest.mark.parametrize(
    ("filters", "traces", "spans"),
    [
        (ANY, {"root"}, {"root", "call"}),
        (_filters(provider="openai", model="gpt"), {"root"}, {"call"}),
        (_filters(agent="planner"), {"root"}, {"root"}),
        (_filters(agent="writer"), set(), {"call"}),
        (_filters(workflow="flow"), {"root"}, {"root"}),
        (_filters(environment="prod"), {"root"}, {"root", "call"}),
        (_filters(status="error"), set(), {"call"}),
        (_filters(metadata={"step": "x"}), {"root"}, {"call"}),
        (_filters(provider="openai", agent="planner"), {"root"}, set()),
    ],
)
def test_traces_match_by_any_call_and_spans_by_their_own_values(
    migrated_database_url: str, filters: Filters, traces: set[str], spans: set[str]
) -> None:
    with sender(migrated_database_url) as source, sender(migrated_database_url) as other:
        root = span(name="root", agent_name="planner", workflow_name="flow", environment="prod")
        call = span(
            name="call",
            kind="llm",
            trace_id=root["trace_id"],
            parent_span_id=root["span_id"],
            agent_name="writer",
            environment="prod",
            status="error",
            error={"type": "E", "message": None},
            llm={"provider": "openai", "model": "gpt", "usage": None},
            metadata={"step": "x"},
        )
        assert source.send(root, call).json()["accepted"] == 2
        assert other.send(span(name="foreign", agent_name="planner")).json()["accepted"] == 1
        project = source.project_id

    found = _names(migrated_database_url, TraceRow, trace_conditions(project, HOUR, filters))
    assert found == traces
    found = _names(migrated_database_url, SpanRow, span_conditions(project, HOUR, filters))
    assert found == spans


def test_rows_outside_the_range_do_not_match(migrated_database_url: str) -> None:
    with sender(migrated_database_url) as source:
        source.send(span(name="now"))
        project = source.project_id
    past = TimeRange(NOW - timedelta(days=2), NOW - timedelta(days=1))

    for table, conditions in (
        (TraceRow, trace_conditions(project, past, ANY)),
        (SpanRow, span_conditions(project, past, ANY)),
    ):
        assert _names(migrated_database_url, table, conditions) == set()
