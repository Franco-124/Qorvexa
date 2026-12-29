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


def _llm(**values: object) -> dict[str, object]:
    return {
        "kind": "llm",
        "provider": "openai",
        "model": "gpt-4o-mini",
        "cost_source": "calculated",
        "cost_amount": Decimal("0.0012"),
        "cost_currency": "USD",
        **values,
    }


async def _span(connection: AsyncConnection, project_id: uuid.UUID, **values: object) -> None:
    row: dict[str, object] = {
        "project_id": project_id,
        "span_id": uuid.uuid4().hex[:16],
        "trace_id": TRACE_ID,
        "event_id": uuid.uuid4(),
        "kind": "tool",
        "name": "lookup",
        "status": "success",
        "start_time": START,
        "end_time": END,
        "duration_ms": 1000.0,
        "sdk_name": "qorvexa-python",
        "sdk_version": "0.1.0",
        **values,
    }
    await insert_row(connection, "spans", row)


async def test_new_trace_starts_with_zero_counts_and_flags(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    row = (
        await connection.execute(
            text(
                "SELECT span_count, input_tokens, usage_unknown_count, cost_amount, "
                "cost_currency, cost_unavailable_count, metadata FROM traces "
                "WHERE project_id = :id"
            ),
            {"id": project_id},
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


async def test_llm_span_with_unknown_usage_and_cost_is_accepted(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    await _span(
        connection,
        project_id,
        **_llm(
            cost_source="unavailable",
            cost_amount=None,
            cost_currency=None,
            cost_reason="missing_usage",
        ),
    )

    tokens = await connection.scalar(
        text("SELECT input_tokens FROM spans WHERE project_id = :id"), {"id": project_id}
    )
    assert tokens is None


async def test_usage_on_a_non_llm_span_is_rejected(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    with pytest.raises(IntegrityError, match="ck_spans_usage_only_on_llm"):
        await _span(connection, project_id, input_tokens=10)


async def test_cost_on_a_non_llm_span_is_rejected(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    with pytest.raises(IntegrityError, match="ck_spans_usage_only_on_llm"):
        await _span(
            connection,
            project_id,
            cost_source="calculated",
            cost_amount=Decimal(1),
            cost_currency="USD",
        )


@pytest.mark.parametrize("missing", ["provider", "model", "cost_source"])
async def test_llm_span_requires_provider_model_and_cost_source(
    connection: AsyncConnection, project_id: uuid.UUID, missing: str
) -> None:
    with pytest.raises(IntegrityError, match="ck_spans_llm_required_fields"):
        await _span(connection, project_id, **_llm(**{missing: None}))


async def test_cached_and_cache_write_tokens_cannot_exceed_input(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    usage = {"input_tokens": 100, "cached_input_tokens": 60, "cache_write_input_tokens": 41}

    with pytest.raises(IntegrityError, match="ck_spans_input_token_subsets"):
        await _span(connection, project_id, **_llm(**usage))


async def test_reasoning_tokens_cannot_exceed_output(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    with pytest.raises(IntegrityError, match="ck_spans_reasoning_within_output"):
        await _span(connection, project_id, **_llm(output_tokens=10, reasoning_tokens=11))


async def test_negative_tokens_are_rejected(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    with pytest.raises(IntegrityError, match="ck_spans_tokens_non_negative"):
        await _span(connection, project_id, **_llm(reasoning_tokens=-1))


async def test_unavailable_cost_cannot_carry_an_amount(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    with pytest.raises(IntegrityError, match="ck_spans_cost_amount_matches_source"):
        await _span(connection, project_id, **_llm(cost_source="unavailable"))


async def test_known_cost_requires_an_amount(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    with pytest.raises(IntegrityError, match="ck_spans_cost_amount_matches_source"):
        await _span(connection, project_id, **_llm(cost_amount=None))


async def test_span_cannot_end_before_it_starts(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    with pytest.raises(IntegrityError, match="ck_spans_time_order"):
        await _span(connection, project_id, end_time=START - timedelta(seconds=1))


async def test_duplicate_event_id_is_rejected(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    event_id = uuid.uuid4()
    await _span(connection, project_id, event_id=event_id)

    with pytest.raises(IntegrityError, match="uq_spans_project_event"):
        await _span(connection, project_id, event_id=event_id)


async def test_span_requires_its_trace(connection: AsyncConnection, project_id: uuid.UUID) -> None:
    with pytest.raises(IntegrityError, match="fk_spans_trace"):
        await _span(connection, project_id, trace_id="0" * 31 + "1")


async def test_child_span_can_arrive_before_its_parent(
    connection: AsyncConnection, project_id: uuid.UUID
) -> None:
    await _span(connection, project_id, parent_span_id="a3ce929d0e0e4736")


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

    attributes = await connection.scalar(
        text("SELECT attributes FROM span_events WHERE project_id = :id"), {"id": project_id}
    )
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
