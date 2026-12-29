"""Pure cost engine: pick the price in effect and calculate the cost of one LLM call (ADR 0004)."""

from collections.abc import Iterable
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext

from app.pricing.types import Cost, CostReason, CostSource, PriceRecord, ReportedCost, Usage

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

    estimated = _lacks_needed_price(usage, price)
    return Cost(
        source=CostSource.ESTIMATED if estimated else CostSource.CALCULATED,
        amount=_amount(usage.input_tokens, usage.output_tokens, usage, price),
        currency=price.currency,
        reason=CostReason.MISSING_PRICE_DIMENSION if estimated else None,
        method=COST_METHOD,
        pricing_record_id=price.id,
    )


def _lacks_needed_price(usage: Usage, price: PriceRecord) -> bool:
    return bool(
        (usage.cached_input_tokens and price.cached_input_per_mtok is None)
        or (usage.cache_write_input_tokens and price.cache_write_per_mtok is None)
    )


def _amount(input_tokens: int, output_tokens: int, usage: Usage, price: PriceRecord) -> Decimal:
    """Price every token once: cache reads and writes are taken out of the input total."""
    cached = usage.cached_input_tokens or 0
    cache_write = usage.cache_write_input_tokens or 0
    with localcontext(prec=_PRECISION):
        total = (
            (input_tokens - cached - cache_write) * price.input_per_mtok
            + cached * _or_input_price(price.cached_input_per_mtok, price)
            + cache_write * _or_input_price(price.cache_write_per_mtok, price)
            + output_tokens * price.output_per_mtok
        )
        return (total / _TOKENS_PER_PRICE_UNIT).quantize(_AMOUNT_SCALE, rounding=ROUND_HALF_UP)


def _or_input_price(dimension: Decimal | None, price: PriceRecord) -> Decimal:
    return price.input_per_mtok if dimension is None else dimension
