"""Cost engine: price selection, calculation, precedence and reasons (ADR 0004)."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext

import pytest

from app.pricing.engine import calculate_cost, select_price
from app.pricing.types import (
    Cost,
    CostReason,
    CostSource,
    LongContextPrice,
    PriceRecord,
    ReportedCost,
    Usage,
)

JAN = datetime(2026, 1, 1, tzinfo=UTC)
JUN = datetime(2026, 6, 1, tzinfo=UTC)
DEC = datetime(2026, 12, 1, tzinfo=UTC)
INSTANT = timedelta(microseconds=1)


OPENAI = PriceRecord(
    id=uuid.uuid4(),
    provider="openai",
    model="gpt-4.1-mini",
    aliases=frozenset(),
    input_per_mtok=Decimal("0.40"),
    output_per_mtok=Decimal("1.60"),
    cached_input_per_mtok=Decimal("0.10"),
    cache_write_per_mtok=None,
    currency="USD",
    effective_from=JAN,
    effective_to=None,
)
ANTHROPIC = replace(
    OPENAI,
    provider="anthropic",
    model="claude",
    input_per_mtok=Decimal(3),
    output_per_mtok=Decimal(15),
    cached_input_per_mtok=Decimal("0.30"),
    cache_write_per_mtok=Decimal("3.75"),
)
NO_CACHE_PRICES = replace(OPENAI, cached_input_per_mtok=None)


@pytest.mark.parametrize(
    ("usage", "price", "amount"),
    [
        pytest.param(Usage(1000, 500), OPENAI, "0.0012", id="input-and-output"),
        pytest.param(Usage(1000, 500, 200), OPENAI, "0.00114", id="cached-not-counted-twice"),
        pytest.param(Usage(1000, 0, 1000), OPENAI, "0.0001", id="everything-cached"),
        pytest.param(
            Usage(2400, 310, 2000, 300), ANTHROPIC, "0.006675", id="cache-read-and-cache-write"
        ),
        pytest.param(
            Usage(1000, 500, reasoning_tokens=400), OPENAI, "0.0012", id="reasoning-is-in-output"
        ),
        pytest.param(Usage(0, 0), OPENAI, "0", id="known-zero-usage-costs-zero"),
        pytest.param(
            Usage(1000, 500, 0, 0), NO_CACHE_PRICES, "0.0012", id="zero-cache-needs-no-cache-price"
        ),
        pytest.param(
            Usage(1000, 500), NO_CACHE_PRICES, "0.0012", id="unreported-cache-needs-no-cache-price"
        ),
        pytest.param(
            Usage(1000, 500),
            replace(OPENAI, input_per_mtok=Decimal(0), output_per_mtok=Decimal(0)),
            "0",
            id="free-model-costs-zero",
        ),
    ],
)
def test_calculated_cost(usage: Usage, price: PriceRecord, amount: str) -> None:
    assert calculate_cost(usage, price) == Cost(
        source=CostSource.CALCULATED,
        amount=Decimal(amount),
        currency="USD",
        method="v1",
        pricing_record_id=price.id,
    )


@pytest.mark.parametrize(
    ("usage", "price", "amount"),
    [
        pytest.param(Usage(1000, 500, 200), NO_CACHE_PRICES, "0.0012", id="no-cached-price"),
        pytest.param(Usage(1000, 500, 200, 100), OPENAI, "0.00114", id="no-cache-write-price"),
    ],
)
def test_missing_price_dimension_is_estimated_at_the_input_price(
    usage: Usage, price: PriceRecord, amount: str
) -> None:
    assert calculate_cost(usage, price) == Cost(
        source=CostSource.ESTIMATED,
        amount=Decimal(amount),
        currency="USD",
        reason=CostReason.MISSING_PRICE_DIMENSION,
        method="v1",
        pricing_record_id=price.id,
    )


@pytest.mark.parametrize(
    ("usage", "price", "reason"),
    [
        pytest.param(Usage(1000, 500), None, CostReason.UNKNOWN_MODEL, id="unknown-model"),
        pytest.param(None, OPENAI, CostReason.MISSING_USAGE, id="no-usage"),
        pytest.param(Usage(None, 500), OPENAI, CostReason.MISSING_USAGE, id="no-input"),
        pytest.param(Usage(1000, None), OPENAI, CostReason.MISSING_USAGE, id="no-output"),
        pytest.param(None, None, CostReason.UNKNOWN_MODEL, id="unknown-model-wins"),
    ],
)
def test_unavailable_cost_has_a_reason_and_no_amount(
    usage: Usage | None, price: PriceRecord | None, reason: CostReason
) -> None:
    cost = calculate_cost(usage, price)

    assert cost == Cost(source=CostSource.UNAVAILABLE, reason=reason)
    assert cost.amount is None


@pytest.mark.parametrize("price", [OPENAI, None])
@pytest.mark.parametrize("usage", [Usage(1000, 500), None])
def test_reported_cost_takes_precedence(usage: Usage | None, price: PriceRecord | None) -> None:
    cost = calculate_cost(usage, price, ReportedCost(Decimal("0.0042"), "USD"))

    assert cost == Cost(
        source=CostSource.PROVIDER_REPORTED, amount=Decimal("0.0042"), currency="USD"
    )


def test_amount_is_rounded_half_up_to_the_stored_scale() -> None:
    price = replace(OPENAI, input_per_mtok=Decimal("0.00005"))

    assert calculate_cost(Usage(1, 0), price).amount == Decimal("0.0000000001")


def test_amount_does_not_depend_on_the_ambient_decimal_precision() -> None:
    with localcontext(prec=3):
        cost = calculate_cost(Usage(123_456_789, 0), OPENAI)

    assert cost.amount == Decimal("49.3827156")


LONG = LongContextPrice(
    above_input_tokens=1000,
    input_per_mtok=Decimal(4),
    output_per_mtok=Decimal(8),
    cached_input_per_mtok=Decimal(1),
    cache_write_per_mtok=None,
)


@pytest.mark.parametrize(
    ("usage", "source", "amount"),
    [
        pytest.param(Usage(1000, 100), "calculated", "0.00056", id="at-the-threshold"),
        pytest.param(Usage(1001, 100), "calculated", "0.004804", id="all-tokens-at-long-prices"),
        pytest.param(Usage(1001, 100, 1000), "calculated", "0.001804", id="cached-tokens-count"),
        pytest.param(Usage(1001, 100, 0, 1), "estimated", "0.004804", id="no-long-cache-write"),
    ],
)
def test_long_context_price(usage: Usage, source: str, amount: str) -> None:
    price = replace(OPENAI, cache_write_per_mtok=Decimal("0.5"), long_context=LONG)

    cost = calculate_cost(usage, price)

    assert (cost.source, cost.amount) == (source, Decimal(amount))
    assert cost.pricing_record_id == price.id


def test_amount_keeps_the_currency_of_the_price() -> None:
    assert calculate_cost(Usage(1, 1), replace(OPENAI, currency="EUR")).currency == "EUR"


@pytest.mark.parametrize(
    "values",
    [
        {"input_tokens": -1},
        {"output_tokens": -1},
        {"input_tokens": 10, "cached_input_tokens": 11},
        {"input_tokens": 10, "cached_input_tokens": 6, "cache_write_input_tokens": 5},
        {"output_tokens": 10, "reasoning_tokens": 11},
    ],
)
def test_inconsistent_usage_is_rejected(values: dict[str, int]) -> None:
    with pytest.raises(ValueError, match="tokens"):
        Usage(**values)


def test_subsets_of_an_unknown_total_are_accepted() -> None:
    assert Usage(cached_input_tokens=5, reasoning_tokens=5).input_tokens is None


@pytest.mark.parametrize("amount", ["-0.01", "NaN", "Infinity"])
def test_invalid_reported_amounts_are_rejected(amount: str) -> None:
    with pytest.raises(ValueError, match="reported cost"):
        ReportedCost(Decimal(amount), "USD")


OLD = replace(
    OPENAI, id=uuid.uuid4(), aliases=frozenset({"gpt-4.1-mini-2025-04-14"}), effective_to=JUN
)
NEW = replace(OPENAI, aliases=frozenset({"gpt-4.1-mini-2025-04-14"}), effective_from=JUN)


@pytest.mark.parametrize("model", ["gpt-4.1-mini", "gpt-4.1-mini-2025-04-14"])
@pytest.mark.parametrize(
    ("at", "expected"),
    [
        pytest.param(JAN - INSTANT, None, id="before-any-price"),
        pytest.param(JAN, OLD, id="start-is-inclusive"),
        pytest.param(JUN - INSTANT, OLD, id="historical-price"),
        pytest.param(JUN, NEW, id="end-is-exclusive"),
        pytest.param(DEC, NEW, id="open-range"),
    ],
)
def test_select_price_in_effect(model: str, at: datetime, expected: PriceRecord | None) -> None:
    assert select_price([NEW, OLD], "openai", model, at) is expected


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("openai", "gpt-4.1"),
        ("openai", "gpt-4.1-mini-2026-01-01"),
        ("openai", "GPT-4.1-mini"),
        ("azure", "gpt-4.1-mini"),
    ],
)
def test_select_price_never_guesses_a_model(provider: str, model: str) -> None:
    assert select_price([OLD, NEW], provider, model, DEC) is None


def test_select_price_prefers_the_model_name_over_an_alias() -> None:
    alias = replace(OPENAI, model="other", aliases=frozenset({"gpt-4.1-mini"}))

    assert select_price([alias, OPENAI], "openai", "gpt-4.1-mini", DEC) is OPENAI


def test_select_price_refuses_an_alias_shared_by_two_models() -> None:
    first = replace(OPENAI, model="a", aliases=frozenset({"latest"}))
    second = replace(OPENAI, model="b", aliases=frozenset({"latest"}))

    assert select_price([first, second], "openai", "latest", DEC) is None
