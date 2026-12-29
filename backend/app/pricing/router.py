"""``/api/v1/pricing`` (API_CONTRACTS §9). HTTP only: rules live in ``app.pricing.service``."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel

from app.auth.dependencies import CurrentAdmin, Factory, current_admin
from app.core.timestamps import UtcTimestamp
from app.pricing import service
from app.pricing.schemas import LongContext, PriceCreate, Prices, to_record
from app.pricing.types import LongContextPrice, PriceRecord

router = APIRouter(prefix="/pricing", tags=["pricing"], dependencies=[Depends(current_admin)])


class PriceOut(BaseModel):
    id: uuid.UUID
    provider: str
    model: str
    aliases: list[str]
    prices_per_million: Prices
    long_context: LongContext | None
    currency: str
    effective_from: UtcTimestamp
    effective_to: UtcTimestamp | None
    source: str
    origin: Literal["catalog", "admin"]


class PriceList(BaseModel):
    data: list[PriceOut]


def _to_prices(rates: PriceRecord | LongContextPrice) -> Prices:
    return Prices(
        input=rates.input_per_mtok,
        cached_input=rates.cached_input_per_mtok,
        cache_write=rates.cache_write_per_mtok,
        output=rates.output_per_mtok,
    )


def _to_out(entry: service.RegisteredPrice) -> PriceOut:
    price = entry.price
    tier = price.long_context
    return PriceOut(
        id=price.id,
        provider=price.provider,
        model=price.model,
        aliases=sorted(price.aliases),
        prices_per_million=_to_prices(price),
        long_context=tier
        and LongContext(
            above_input_tokens=tier.above_input_tokens, prices_per_million=_to_prices(tier)
        ),
        currency=price.currency,
        effective_from=price.effective_from,
        effective_to=price.effective_to,
        source=entry.source,
        origin="admin" if entry.catalog_version is None else "catalog",
    )


@router.get("")
async def list_prices(
    factory: Factory,
    provider: str | None = None,
    model: str | None = None,
    at: AwareDatetime | None = None,
    include_history: bool = False,
) -> PriceList:
    moment = None if include_history else at or datetime.now(UTC)
    entries = await service.list_prices(factory, provider, model, moment)
    return PriceList(data=[_to_out(entry) for entry in entries])


# ``:path`` because model names can contain slashes (``meta-llama/Llama-3``).
@router.get("/{provider}/{model:path}")
async def get_price(
    provider: str, model: str, factory: Factory, at: AwareDatetime | None = None
) -> PriceOut:
    return _to_out(await service.get_price(factory, provider, model, at or datetime.now(UTC)))


@router.post("", status_code=201)
async def add_price(body: PriceCreate, factory: Factory, admin: CurrentAdmin) -> PriceOut:
    price = to_record(body)
    return _to_out(await service.add_price(factory, price, body.source, admin.user_id))
