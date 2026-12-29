"""Pure cost engine: pick the price in effect and calculate the cost of one LLM call (ADR 0004)."""

from collections.abc import Iterable
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext

from app.pricing.types import (
    Cost,
    CostReason,
    CostSource,
    LongContextPrice,
    PriceRecord,
    ReportedCost,
    Usage,
)

Rates = PriceRecord | LongContextPrice

# Bump when the formula changes, so that stored costs stay reproducible.
COST_METHOD = "v1"

_TOKENS_PER_PRICE_UNIT = 1_000_000
_AMOUNT_SCALE = Decimal("1E-10")  # spans.cost_amount is numeric(20,10)
_PRECISION = 60  # bigint tokens times numeric(18,9) prices, without rounding on the way


def select_price(
    records: Iterable[PriceRecord], provider: str, model: str, at: datetime
) -> PriceRecord | None:
    """Return the price of ``model`` in effect at ``at``, or ``None`` when it is unknown.

    Matching is exact, on the model name first and then on aliases. An alias shared by several
    models is ambiguous and matches none of them.
    """
    in_effect = [r for r in records if r.provider == provider and r.in_effect_at(at)]
    by_name = [r for r in in_effect if r.model == model]
    matches = by_name or [r for r in in_effect if model in r.aliases]
    return matches[0] if len(matches) == 1 else None


def calculate_cost(
    usage: Usage | None, price: PriceRecord | None, reported: ReportedCost | None = None
) -> Cost:
    """Return the cost of one LLM call from the best source available.

    Precedence: reported by the provider, calculated, estimated, unavailable.
    """
    if reported is not None:
        return Cost(CostSource.PROVIDER_REPORTED, reported.amount, reported.currency)
    if price is None:
        return Cost(CostSource.UNAVAILABLE, reason=CostReason.UNKNOWN_MODEL)
    if usage is None or usage.input_tokens is None or usage.output_tokens is None:
        return Cost(CostSource.UNAVAILABLE, reason=CostReason.MISSING_USAGE)

    rates = _rates_for(usage.input_tokens, price)
    estimated = _lacks_needed_price(usage, rates)
    return Cost(
        source=CostSource.ESTIMATED if estimated else CostSource.CALCULATED,
        amount=_amount(usage.input_tokens, usage.output_tokens, usage, rates),
        currency=price.currency,
        reason=CostReason.MISSING_PRICE_DIMENSION if estimated else None,
        method=COST_METHOD,
        pricing_record_id=price.id,
    )


def _rates_for(input_tokens: int, price: PriceRecord) -> Rates:
    """The tier of the whole call: long prompts pay the long prices for every token."""
    tier = price.long_context
    return tier if tier is not None and input_tokens > tier.above_input_tokens else price


def _lacks_needed_price(usage: Usage, rates: Rates) -> bool:
    return bool(
        (usage.cached_input_tokens and rates.cached_input_per_mtok is None)
        or (usage.cache_write_input_tokens and rates.cache_write_per_mtok is None)
    )


def _amount(input_tokens: int, output_tokens: int, usage: Usage, rates: Rates) -> Decimal:
    """Price every token once: cache reads and writes are taken out of the input total."""
    cached = usage.cached_input_tokens or 0
    cache_write = usage.cache_write_input_tokens or 0
    with localcontext(prec=_PRECISION):
        total = (
            (input_tokens - cached - cache_write) * rates.input_per_mtok
            + cached * _or_input_price(rates.cached_input_per_mtok, rates)
            + cache_write * _or_input_price(rates.cache_write_per_mtok, rates)
            + output_tokens * rates.output_per_mtok
        )
        return (total / _TOKENS_PER_PRICE_UNIT).quantize(_AMOUNT_SCALE, rounding=ROUND_HALF_UP)


def _or_input_price(dimension: Decimal | None, rates: Rates) -> Decimal:
    return rates.input_per_mtok if dimension is None else dimension
