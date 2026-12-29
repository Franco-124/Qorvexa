"""Values the cost engine works with (ADR 0004). ``None`` always means unknown, never zero."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class CostSource(StrEnum):
    PROVIDER_REPORTED = "provider_reported"
    CALCULATED = "calculated"
    ESTIMATED = "estimated"
    UNAVAILABLE = "unavailable"


class CostReason(StrEnum):
    """Why a cost is estimated or unavailable."""

    UNKNOWN_MODEL = "unknown_model"
    MISSING_USAGE = "missing_usage"
    MISSING_PRICE_DIMENSION = "missing_price_dimension"


@dataclass(frozen=True, slots=True)
class Usage:
    """Normalized token usage. Totals include their subsets."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    cache_write_input_tokens: int | None = None
    reasoning_tokens: int | None = None

    def __post_init__(self) -> None:
        cached = self.cached_input_tokens or 0
        cache_write = self.cache_write_input_tokens or 0
        reasoning = self.reasoning_tokens or 0
        counts = (self.input_tokens or 0, self.output_tokens or 0, cached, cache_write, reasoning)
        if min(counts) < 0:
            raise ValueError("tokens must not be negative")
        if self.input_tokens is not None and cached + cache_write > self.input_tokens:
            raise ValueError("cached and cache-write tokens must not exceed input_tokens")
        if self.output_tokens is not None and reasoning > self.output_tokens:
            raise ValueError("reasoning_tokens must not exceed output_tokens")


@dataclass(frozen=True, slots=True)
class LongContextPrice:
    """Prices of every token of a call with more than ``above_input_tokens`` input tokens."""

    above_input_tokens: int
    input_per_mtok: Decimal
    output_per_mtok: Decimal
    cached_input_per_mtok: Decimal | None
    cache_write_per_mtok: Decimal | None


@dataclass(frozen=True, slots=True)
class PriceRecord:
    """Price of one model, per million tokens, in ``[effective_from, effective_to)``."""

    id: uuid.UUID
    provider: str
    model: str
    aliases: frozenset[str]
    input_per_mtok: Decimal
    output_per_mtok: Decimal
    cached_input_per_mtok: Decimal | None
    cache_write_per_mtok: Decimal | None
    currency: str
    effective_from: datetime
    effective_to: datetime | None
    long_context: LongContextPrice | None = None

    def in_effect_at(self, at: datetime) -> bool:
        return self.effective_from <= at and (self.effective_to is None or at < self.effective_to)


@dataclass(frozen=True, slots=True)
class ReportedCost:
    """Cost stated by the provider itself."""

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if not self.amount.is_finite() or self.amount < 0:
            raise ValueError("reported cost must be a non-negative number")


@dataclass(frozen=True, slots=True)
class Cost:
    """Outcome stored on an ``llm`` span. ``amount`` is ``None`` only when unavailable."""

    source: CostSource
    amount: Decimal | None = None
    currency: str | None = None
    reason: CostReason | None = None
    method: str | None = None
    pricing_record_id: uuid.UUID | None = None
