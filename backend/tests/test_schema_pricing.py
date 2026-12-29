"""Constraints of the pricing tables (DATA_MODEL §5, ADR 0004)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.db import insert_row

pytestmark = pytest.mark.anyio

JAN = datetime(2026, 1, 1, tzinfo=UTC)
JUN = datetime(2026, 6, 1, tzinfo=UTC)
DEC = datetime(2026, 12, 1, tzinfo=UTC)


async def _price(connection: AsyncConnection, **values: object) -> uuid.UUID:
    record_id = uuid.uuid4()
    row: dict[str, object] = {
        "id": record_id,
        "provider": "openai",
        "model": "gpt-4o-mini",
        "input_per_mtok": Decimal("0.15"),
        "output_per_mtok": Decimal("0.60"),
        "effective_from": JAN,
        "source": "https://openai.com/api/pricing",
        **values,
    }
    await insert_row(connection, "pricing_records", row)
    return record_id


async def test_new_price_defaults(connection: AsyncConnection) -> None:
    record_id = await _price(connection)

    row = (
        await connection.execute(
            text(
                "SELECT aliases, currency, effective_to, cached_input_per_mtok "
                "FROM pricing_records WHERE id = :id"
            ),
            {"id": record_id},
        )
    ).one()

    assert tuple(row) == ([], "USD", None, None)


async def test_two_open_prices_for_one_model_are_rejected(connection: AsyncConnection) -> None:
    await _price(connection)

    with pytest.raises(IntegrityError, match="ex_pricing_records_no_overlap"):
        await _price(connection, effective_from=JUN)


async def test_overlapping_closed_prices_are_rejected(connection: AsyncConnection) -> None:
    await _price(connection, effective_to=JUN)

    with pytest.raises(IntegrityError, match="ex_pricing_records_no_overlap"):
        await _price(connection, effective_from=datetime(2026, 5, 1, tzinfo=UTC), effective_to=DEC)


async def test_adjacent_prices_are_accepted(connection: AsyncConnection) -> None:
    await _price(connection, effective_to=JUN)

    await _price(connection, effective_from=JUN)


async def test_other_models_may_overlap(connection: AsyncConnection) -> None:
    await _price(connection)

    await _price(connection, model="gpt-4o")
    await _price(connection, provider="azure")


async def test_price_range_must_move_forward(connection: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_pricing_records_effective_range"):
        await _price(connection, effective_from=JUN, effective_to=JUN)


@pytest.mark.parametrize(
    "column", ["input_per_mtok", "output_per_mtok", "cached_input_per_mtok", "cache_write_per_mtok"]
)
async def test_negative_prices_are_rejected(connection: AsyncConnection, column: str) -> None:
    with pytest.raises(IntegrityError, match="ck_pricing_records_prices_non_negative"):
        await _price(connection, **{column: Decimal("-0.01")})


async def test_catalog_version_must_exist(connection: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="pricing_records_catalog_version_fkey"):
        await _price(connection, catalog_version="2026.12.1")


async def test_catalog_rows_reference_their_version(connection: AsyncConnection) -> None:
    await insert_row(
        connection,
        "pricing_catalog_versions",
        {"version": "2026.12.1", "source": "pricing/catalog.json", "record_count": 1},
    )

    await _price(connection, catalog_version="2026.12.1")


TIER = {
    "long_context_above_tokens": 100_000,
    "long_input_per_mtok": Decimal(1),
    "long_output_per_mtok": Decimal(2),
}


@pytest.mark.parametrize(
    "changes",
    [
        {"long_context_above_tokens": None},
        {"long_input_per_mtok": None},
        {"long_output_per_mtok": None},
        {"long_context_above_tokens": 0},
        {"long_cached_input_per_mtok": Decimal(-1)},
    ],
)
async def test_long_context_tier_is_complete_or_absent(
    connection: AsyncConnection, changes: dict[str, object]
) -> None:
    with pytest.raises(IntegrityError, match="ck_pricing_records_long_context"):
        await _price(connection, **{**TIER, **changes})


async def test_long_context_cache_price_needs_a_tier(connection: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_pricing_records_long_context"):
        await _price(connection, long_cache_write_per_mtok=Decimal(1))
