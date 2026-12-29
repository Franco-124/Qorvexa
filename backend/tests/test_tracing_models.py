"""The ORM models match the tables that the migrations create."""

import dataclasses

import pytest
from sqlalchemy import Connection, inspect
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.database import Base
from app.tracing.models import SpanEventRow, SpanRow, TraceRow
from app.tracing.records import NewEvent, NewSpan

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("model", [TraceRow, SpanRow, SpanEventRow])
async def test_models_match_the_migrated_tables(
    connection: AsyncConnection, model: type[Base]
) -> None:
    def columns(sync: Connection) -> dict[str, bool]:
        found = inspect(sync).get_columns(model.__tablename__)
        return {str(column["name"]): bool(column["nullable"]) for column in found}

    mapped = {str(c.name): bool(c.nullable) for c in model.__table__.columns}

    assert await connection.run_sync(columns) == mapped


@pytest.mark.parametrize(("record", "model"), [(NewSpan, SpanRow), (NewEvent, SpanEventRow)])
def test_new_records_fill_every_column(record: type, model: type[Base]) -> None:
    names = {f.name for f in dataclasses.fields(record)}

    assert names | {"project_id", "ingested_at"} == set(model.__table__.columns.keys())
