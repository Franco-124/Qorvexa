"""Totals of LLM calls, as every read endpoint shows them. Unknown is ``None``, never zero."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, PlainSerializer

Money = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.10f}", return_type=str)]


class Tokens(BaseModel):
    """Sums of the known values. ``unknown_count`` calls did not report their usage."""

    input: int | None
    output: int | None
    cached_input: int | None
    reasoning: int | None
    unknown_count: int


class Cost(BaseModel):
    """Sum of the known costs. It is a lower bound unless ``complete``."""

    amount: Money | None
    currency: str
    unavailable_count: int
    estimated_count: int
    complete: bool
