"""Analytics as the API shows them (API_CONTRACTS §8). Unknown values are ``None``, never zero."""

from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from app.core.totals import Cost, Money, Tokens
from app.tracing.aggregates import CallTotals, ExecutionTotals


class Latency(BaseModel):
    """``None`` without calls."""

    avg: float | None
    p50: float | None
    p95: float | None
    p99: float | None


class ModelRow(BaseModel):
    provider: str
    model: str
    requests: int
    cost: Cost
    cost_per_execution: Money | None
    tokens: Tokens
    latency_ms: Latency
    error_rate: float | None


class ModelList(BaseModel):
    data: list[ModelRow]


class ExecutionRow(BaseModel):
    executions: int
    cost: Cost
    cost_per_execution: Money | None
    tokens: Tokens
    latency_ms: Latency
    error_rate: float | None


class AgentRow(ExecutionRow):
    agent_name: str


class AgentList(BaseModel):
    data: list[AgentRow]


class WorkflowRow(ExecutionRow):
    workflow_name: str
    agents: list[str]


class WorkflowList(BaseModel):
    data: list[WorkflowRow]


def to_cost(totals: CallTotals) -> Cost:
    # The sum of no calls is zero. The sum of calls without a known cost is unknown.
    nothing = Decimal(0) if totals.requests == 0 else None
    return Cost(
        amount=nothing if totals.cost is None else totals.cost,
        currency="USD",
        unavailable_count=totals.cost_unavailable,
        estimated_count=totals.cost_estimated,
        complete=totals.cost_unavailable == 0,
    )


def to_tokens(totals: CallTotals) -> Tokens:
    def known(value: int | None) -> int | None:
        return 0 if value is None and totals.requests == 0 else value

    return Tokens(
        input=known(totals.input_tokens),
        output=known(totals.output_tokens),
        cached_input=known(totals.cached_input_tokens),
        reasoning=known(totals.reasoning_tokens),
        unknown_count=totals.usage_unknown,
    )


def to_latency(totals: CallTotals | ExecutionTotals) -> Latency:
    return Latency(
        avg=totals.latency_avg,
        p50=totals.latency_p50,
        p95=totals.latency_p95,
        p99=totals.latency_p99,
    )


def rate(part: int, total: int) -> float | None:
    return part / total if total else None


def to_model_row(totals: CallTotals) -> ModelRow:
    provider, model = totals.group
    return ModelRow(
        provider=provider,
        model=model,
        requests=totals.requests,
        cost=to_cost(totals),
        cost_per_execution=None if totals.cost is None else totals.cost / totals.requests,
        tokens=to_tokens(totals),
        latency_ms=to_latency(totals),
        error_rate=rate(totals.errors, totals.requests),
    )


def to_execution_fields(calls: CallTotals, executions: ExecutionTotals) -> dict[str, Any]:
    """Cost and tokens come from the LLM calls; latency and errors, from the executions."""
    cost = to_cost(calls)
    count = executions.executions
    return {
        "executions": count,
        "cost": cost,
        "cost_per_execution": None if cost.amount is None or not count else cost.amount / count,
        "tokens": to_tokens(calls),
        "latency_ms": to_latency(executions),
        "error_rate": rate(executions.errors, count),
    }
