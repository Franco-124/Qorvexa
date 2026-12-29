"""``/api/v1/pricing`` (API_CONTRACTS §9). HTTP only: rules live in ``app.pricing.service``."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
    PlainSerializer,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from app.auth.dependencies import CurrentAdmin, Factory, current_admin
from app.core.ids import uuid7
from app.core.timestamps import UtcTimestamp
from app.pricing import service
from app.pricing.types import LongContextPrice, PriceRecord

router = APIRouter(prefix="/pricing", tags=["pricing"], dependencies=[Depends(current_admin)])

_NO_CONTROL_CHARACTERS = r"^[^\x00-\x1f\x7f]*$"
Provider = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")]
ModelName = Annotated[
    str, StringConstraints(min_length=1, max_length=128, pattern=_NO_CONTROL_CHARACTERS)
]
Source = Annotated[
    str, StringConstraints(min_length=1, max_length=256, pattern=_NO_CONTROL_CHARACTERS)
]
Price = Annotated[
    Decimal,
    Field(ge=0, max_digits=18, decimal_places=9, allow_inf_nan=False),
    PlainSerializer(lambda value: f"{value:.9f}", return_type=str),
]


class Prices(BaseModel):
    input: Price
    cached_input: Price | None = None
    cache_write: Price | None = None
    output: Price


class LongContext(BaseModel):
    """Prices of every token of a call with more than ``above_input_tokens`` input tokens."""

    above_input_tokens: Annotated[int, Field(strict=True, gt=0, le=1_000_000_000)]
    prices_per_million: Prices


class PriceCreate(BaseModel):
    provider: Provider
    model: ModelName
    aliases: Annotated[list[ModelName], Field(max_length=50)] = []
    prices_per_million: Prices
    long_context: LongContext | None = None
    currency: Literal["USD"] = "USD"
    effective_from: AwareDatetime
    source: Source

    @field_validator("aliases")
    @classmethod
    def _aliases_differ_from_the_model(cls, aliases: list[str], info: ValidationInfo) -> list[str]:
        if info.data.get("model") in aliases:
            raise ValueError("must not repeat the model name")
        return aliases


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


def _to_tier(body: LongContext) -> LongContextPrice:
    prices = body.prices_per_million
    return LongContextPrice(
        above_input_tokens=body.above_input_tokens,
        input_per_mtok=prices.input,
        output_per_mtok=prices.output,
        cached_input_per_mtok=prices.cached_input,
        cache_write_per_mtok=prices.cache_write,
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
    prices = body.prices_per_million
    price = PriceRecord(
        id=uuid7(),
        provider=body.provider,
        model=body.model,
        aliases=frozenset(body.aliases),
        input_per_mtok=prices.input,
        output_per_mtok=prices.output,
        cached_input_per_mtok=prices.cached_input,
        cache_write_per_mtok=prices.cache_write,
        currency=body.currency,
        effective_from=body.effective_from,
        effective_to=None,
        long_context=None if body.long_context is None else _to_tier(body.long_context),
    )
    return _to_out(await service.add_price(factory, price, body.source, admin.user_id))
