"""Validated price input, shared by the admin API and the bundled catalog."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
    PlainSerializer,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from app.core.ids import uuid7
from app.pricing.types import LongContextPrice, PriceRecord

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


def _to_tier(body: LongContext) -> LongContextPrice:
    prices = body.prices_per_million
    return LongContextPrice(
        above_input_tokens=body.above_input_tokens,
        input_per_mtok=prices.input,
        output_per_mtok=prices.output,
        cached_input_per_mtok=prices.cached_input,
        cache_write_per_mtok=prices.cache_write,
    )


def to_record(body: PriceCreate) -> PriceRecord:
    """A new open-ended price record, with its own id."""
    prices = body.prices_per_million
    return PriceRecord(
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
