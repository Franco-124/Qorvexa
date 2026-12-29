"""The time limit of the statements that read many rows."""

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.database import create_session_factory, limited_transaction
from app.core.errors import ApiError


def test_a_slow_query_stops_with_an_explanation(migrated_database_url: str) -> None:
    async def query(seconds: float) -> None:
        engine = create_async_engine(migrated_database_url)
        try:
            async with limited_transaction(create_session_factory(engine), seconds) as session:
                await session.execute(text("SELECT pg_sleep(0.3)"))
        finally:
            await engine.dispose()

    asyncio.run(query(5))
    with pytest.raises(ApiError, match="shorter time range") as caught:
        asyncio.run(query(0.05))
    assert caught.value.code == "unavailable"


def test_a_repeated_query_is_always_planned_for_its_values(migrated_database_url: str) -> None:
    """After five runs PostgreSQL may reuse a plan that ignores the project and the period."""

    async def custom_plans() -> tuple[int, int]:
        engine = create_async_engine(migrated_database_url)
        try:
            async with limited_transaction(create_session_factory(engine), 5) as session:
                for number in range(10):
                    await session.execute(text("SELECT CAST(:number AS int)"), {"number": number})
                plans = text(
                    "SELECT generic_plans, custom_plans FROM pg_prepared_statements"
                    " WHERE statement LIKE 'SELECT CAST(%'"
                )
                generic, custom = (await session.execute(plans)).one()
                return generic, custom
        finally:
            await engine.dispose()

    assert asyncio.run(custom_plans()) == (0, 10)
