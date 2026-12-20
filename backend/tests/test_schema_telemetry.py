"""Constraints of the telemetry tables (DATA_MODEL §4, ADR 0003-0005)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.db import insert_row

pytestmark = pytest.mark.anyio

TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"
START = datetime(2026, 12, 20, 12, tzinfo=UTC)
END = START + timedelta(seconds=1)


@pytest.fixture
async def project_id(connection: AsyncConnection) -> uuid.UUID:
    workspace_id = await connection.scalar(text("SELECT id FROM workspaces"))
    new_id = uuid.uuid4()
    await insert_row(
        connection,
        "projects",
        {"id": new_id, "workspace_id": workspace_id, "name": "Bot", "slug": "bot"},
    )
    await insert_row(
        connection,
        "traces",
        {
            "project_id": new_id,
            "trace_id": TRACE_ID,
            "status": "incomplete",
            "start_time": START,
            "end_time": END,
            "duration_ms": 1000.0,
        },
    )
    return new_id


async def test_new_trace_starts_with_zero_counts_and_flags(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    row = (
        await connection.execute(
            text(
                "SELECT span_count, input_tokens, usage_unknown_count, cost_amount, "
                "cost_currency, cost_unavailable_count, metadata FROM traces"
            )
        )
    ).one()

    assert tuple(row) == (0, 0, 0, Decimal(0), "USD", 0, {})


async def test_trace_id_must_be_lowercase_hex(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    with pytest.raises(IntegrityError, match="ck_traces_trace_id_format"):
        await connection.execute(
            text(
                "INSERT INTO traces (project_id, trace_id, status, start_time, end_time, "
                "duration_ms) VALUES (:p, :t, 'incomplete', now(), now(), 0)"
            ),
            {"p": project_id, "t": TRACE_ID.upper()},
        )


async def test_event_can_arrive_before_its_span(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    await insert_row(
        connection,
        "span_events",
        {
            "project_id": project_id,
            "event_id": uuid.uuid4(),
            "trace_id": TRACE_ID,
            "span_id": "a3ce929d0e0e4736",
            "name": "cache.miss",
            "timestamp": START,
        },
    )

    attributes = await connection.scalar(text("SELECT attributes FROM span_events"))
    assert attributes == {}


async def test_event_requires_its_trace(connection: AsyncConnection, project_id: uuid.UUID) -> None:
    with pytest.raises(IntegrityError, match="fk_span_events_trace"):
        await insert_row(
            connection,
            "span_events",
            {
                "project_id": project_id,
                "event_id": uuid.uuid4(),
                "trace_id": "0" * 31 + "1",
                "name": "cache.miss",
                "timestamp": START,
            },
        )
