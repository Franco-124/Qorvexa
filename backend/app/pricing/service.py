"""Pricing registry rules: append-only prices, one per model at any instant (ADR 0004)."""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionFactory, transaction
from app.core.errors import ApiError, ErrorCode, ErrorDetail
from app.pricing import repository
from app.pricing.engine import select_price
from app.pricing.models import CatalogVersionRow, PricingRow
from app.pricing.types import LongContextPrice, PriceRecord

_NO_OVERLAP_CONSTRAINT = "ex_pricing_records_no_overlap"


@dataclass(frozen=True)
class RegisteredPrice:
    """A price and where it came from. ``catalog_version`` is ``None`` for admin prices."""

    price: PriceRecord
    source: str
    catalog_version: str | None


def _to_long_context(row: PricingRow) -> LongContextPrice | None:
    above, input_price, output_price = (
        row.long_context_above_tokens,
        row.long_input_per_mtok,
        row.long_output_per_mtok,
    )
    # A check constraint keeps these three together.
    if above is None or input_price is None or output_price is None:
        return None
    return LongContextPrice(
        above_input_tokens=above,
        input_per_mtok=input_price,
        output_per_mtok=output_price,
        cached_input_per_mtok=row.long_cached_input_per_mtok,
        cache_write_per_mtok=row.long_cache_write_per_mtok,
    )


def _to_record(row: PricingRow) -> PriceRecord:
    return PriceRecord(
        id=row.id,
        provider=row.provider,
        model=row.model,
        aliases=frozenset(row.aliases),
        input_per_mtok=row.input_per_mtok,
        output_per_mtok=row.output_per_mtok,
        cached_input_per_mtok=row.cached_input_per_mtok,
        cache_write_per_mtok=row.cache_write_per_mtok,
        currency=row.currency,
        effective_from=row.effective_from,
        effective_to=row.effective_to,
        long_context=_to_long_context(row),
    )


def _to_registered(row: PricingRow) -> RegisteredPrice:
    return RegisteredPrice(_to_record(row), row.source, row.catalog_version)


def _to_row(
    price: PriceRecord,
    source: str,
    *,
    catalog_version: str | None = None,
    created_by: uuid.UUID | None = None,
) -> PricingRow:
    tier = price.long_context
    return PricingRow(
        id=price.id,
        provider=price.provider,
        model=price.model,
        aliases=sorted(price.aliases),
        input_per_mtok=price.input_per_mtok,
        output_per_mtok=price.output_per_mtok,
        cached_input_per_mtok=price.cached_input_per_mtok,
        cache_write_per_mtok=price.cache_write_per_mtok,
        long_context_above_tokens=tier and tier.above_input_tokens,
        long_input_per_mtok=tier and tier.input_per_mtok,
        long_output_per_mtok=tier and tier.output_per_mtok,
        long_cached_input_per_mtok=tier and tier.cached_input_per_mtok,
        long_cache_write_per_mtok=tier and tier.cache_write_per_mtok,
        currency=price.currency,
        effective_from=price.effective_from,
        effective_to=price.effective_to,
        source=source,
        catalog_version=catalog_version,
        created_by=created_by,
    )


async def load_prices(
    session: AsyncSession, names: Collection[tuple[str, str]]
) -> list[PriceRecord]:
    """Prices of all dates for ``(provider, model or alias)`` pairs, to use with ``select_price``.

    Ingestion calls it once per batch, inside its own transaction.
    """
    return [_to_record(row) for row in await repository.find_by_names(session, names)]


async def list_prices(
    factory: SessionFactory, provider: str | None, model: str | None, at: datetime | None
) -> list[RegisteredPrice]:
    """Prices in effect at ``at``, or the whole history when ``None``."""
    async with transaction(factory) as session:
        rows = await repository.list_prices(session, provider, model, at)
    return [_to_registered(row) for row in rows]


async def get_price(
    factory: SessionFactory, provider: str, model: str, at: datetime
) -> RegisteredPrice:
    """The price that costs would use at ``at``, chosen by the same rule as the cost engine."""
    prices = await list_prices(factory, provider, model, at)
    chosen = select_price([entry.price for entry in prices], provider, model, at)
    if chosen is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Price not found.")
    return next(entry for entry in prices if entry.price is chosen)


def _conflict(message: str, field: str, issue: str) -> ApiError:
    return ApiError(ErrorCode.CONFLICT, message, [ErrorDetail(field=field, issue=issue)])


async def add_price(
    factory: SessionFactory, price: PriceRecord, source: str, admin_id: uuid.UUID
) -> RegisteredPrice:
    """Insert ``price`` and close the open price of the same model when it starts."""
    row = _to_row(price, source, created_by=admin_id)
    start = price.effective_from
    try:
        async with transaction(factory) as session:
            await repository.lock_writes(session)
            if await repository.alias_taken(
                session, price.provider, price.model, price.aliases, start
            ):
                raise _conflict(
                    "Another model already uses one of these aliases.", "aliases", "already in use"
                )
            await repository.close_open_price(session, price.provider, price.model, start)
            await repository.insert_price(session, row)
    except IntegrityError as exc:
        if _NO_OVERLAP_CONSTRAINT not in str(exc.orig):
            raise
        raise _conflict(
            "The price range overlaps an existing one.",
            "effective_from",
            "must be later than the start of the current price",
        ) from None
    return _to_registered(row)


async def load_catalog(
    factory: SessionFactory, version: str, file: str, prices: Sequence[tuple[PriceRecord, str]]
) -> int | None:
    """Insert the ``(price, source)`` pairs of a catalog once; ``None`` if it was loaded before.

    Admin prices win: a model or alias that they already cover is left out. Returns how many
    prices were inserted.
    """
    async with transaction(factory) as session:
        await repository.lock_writes(session)
        if await repository.catalog_loaded(session, version):
            return None
        rows = []
        for price, source in prices:
            name, start = (price.provider, price.model), price.effective_from
            if await repository.catalog_must_skip(session, *name, start):
                continue
            if await repository.alias_taken(session, *name, price.aliases, start):
                continue
            rows.append(_to_row(price, source, catalog_version=version))
        await repository.insert_catalog_version(
            session, CatalogVersionRow(version=version, source=file, record_count=len(rows))
        )
        for row in rows:
            await repository.close_open_price(session, row.provider, row.model, row.effective_from)
            await repository.insert_price(session, row)
    return len(rows)
