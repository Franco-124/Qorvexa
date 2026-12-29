"""SQL for the pricing registry. Every function runs inside the caller's transaction."""

from collections.abc import Collection, Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.pricing.models import PricingRow


def _named(model: str) -> ColumnElement[bool]:
    return or_(PricingRow.model == model, PricingRow.aliases.contains([model]))


def _ends_after(at: datetime) -> ColumnElement[bool]:
    return or_(PricingRow.effective_to.is_(None), PricingRow.effective_to > at)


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
