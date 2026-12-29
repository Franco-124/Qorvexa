"""SQL for the pricing registry. Every function runs inside the caller's transaction."""

from collections.abc import Collection, Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, and_, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.pricing.models import CatalogVersionRow, PricingRow

# Serializes writers, so that the alias check cannot race. Arbitrary, stable value.
_WRITE_LOCK_KEY = 0x51_56_58_50  # "QVXP"


def _named(model: str) -> ColumnElement[bool]:
    return or_(PricingRow.model == model, PricingRow.aliases.contains([model]))


def _ends_after(at: datetime) -> ColumnElement[bool]:
    return or_(PricingRow.effective_to.is_(None), PricingRow.effective_to > at)


async def lock_writes(session: AsyncSession) -> None:
    """Hold a transaction-scoped advisory lock until the transaction ends."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _WRITE_LOCK_KEY})


async def list_prices(
    session: AsyncSession, provider: str | None, model: str | None, at: datetime | None
) -> Sequence[PricingRow]:
    """Prices in effect at ``at`` (every price when ``None``), newest first within a model."""
    statement = select(PricingRow).order_by(
        PricingRow.provider, PricingRow.model, PricingRow.effective_from.desc()
    )
    if provider is not None:
        statement = statement.where(PricingRow.provider == provider)
    if model is not None:
        statement = statement.where(_named(model))
    if at is not None:
        statement = statement.where(PricingRow.effective_from <= at, _ends_after(at))
    return (await session.scalars(statement)).all()


async def find_by_names(
    session: AsyncSession, names: Collection[tuple[str, str]]
) -> Sequence[PricingRow]:
    """Every price, of any date, for the ``(provider, model or alias)`` pairs."""
    if not names:
        return []
    wanted = [and_(PricingRow.provider == provider, _named(model)) for provider, model in names]
    return (await session.scalars(select(PricingRow).where(or_(*wanted)))).all()


async def alias_taken(
    session: AsyncSession, provider: str, model: str, aliases: Collection[str], since: datetime
) -> bool:
    """Whether another model of ``provider`` uses one of ``aliases`` at or after ``since``."""
    statement = select(PricingRow.id).where(
        PricingRow.provider == provider,
        PricingRow.model != model,
        PricingRow.aliases.overlap(list(aliases)),
        _ends_after(since),
    )
    return (await session.scalars(statement.limit(1))).first() is not None


async def close_open_price(session: AsyncSession, provider: str, model: str, at: datetime) -> None:
    """End the open price of a model at ``at``: the only update the registry ever does."""
    await session.execute(
        update(PricingRow)
        .where(
            PricingRow.provider == provider,
            PricingRow.model == model,
            PricingRow.effective_to.is_(None),
            PricingRow.effective_from < at,
        )
        .values(effective_to=at)
    )


async def insert_price(session: AsyncSession, row: PricingRow) -> None:
    session.add(row)
    await session.flush()


async def catalog_loaded(session: AsyncSession, version: str) -> bool:
    return await session.get(CatalogVersionRow, version) is not None


async def insert_catalog_version(session: AsyncSession, row: CatalogVersionRow) -> None:
    session.add(row)
    await session.flush()


async def catalog_must_skip(
    session: AsyncSession, provider: str, model: str, start: datetime
) -> bool:
    """Whether the model has an admin price after ``start``, or any price that starts later."""
    from_admin = and_(PricingRow.catalog_version.is_(None), _ends_after(start))
    statement = select(PricingRow.id).where(
        PricingRow.provider == provider,
        PricingRow.model == model,
        or_(from_admin, PricingRow.effective_from >= start),
    )
    return (await session.scalars(statement.limit(1))).first() is not None
