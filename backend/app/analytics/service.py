"""Analytics of one project (ADR 0010). The SQL over the telemetry tables is in ``app.tracing``."""

import uuid
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.schemas import (
    AgentList,
    AgentRow,
    ModelList,
    WorkflowList,
    WorkflowRow,
    to_execution_fields,
    to_model_row,
)
from app.core.database import SessionFactory, limited_transaction
from app.core.query import Filters, TimeRange
from app.tracing.aggregates import (
    CallTotals,
    ExecutionTotals,
    agents_by_workflow,
    call_totals,
    execution_totals,
)


async def by_model(
    factory: SessionFactory,
    timeout_seconds: float,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
) -> ModelList:
    async with limited_transaction(factory, timeout_seconds) as session:
        rows = await call_totals(
            session, project_id, period, filters, ("provider", "model"), latency=True
        )
    return ModelList(data=[to_model_row(row) for row in rows])


async def _by_name(
    session: AsyncSession,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
    group_by: Literal["agent", "workflow"],
) -> dict[str, dict[str, Any]]:
    """The common fields of each agent or workflow: by cost, then those without LLM calls."""
    calls = {
        str(row.group[0]): row
        for row in await call_totals(session, project_id, period, filters, (group_by,))
    }
    executions = {
        row.name: row
        for row in await execution_totals(session, project_id, period, filters, group_by)
    }
    one_model = filters.provider is not None or filters.model is not None
    # With a model chosen, a name that never called it has nothing to show.
    idle = [] if one_model else sorted(executions.keys() - calls.keys())
    return {
        name: to_execution_fields(
            calls.get(name) or CallTotals.empty(name),
            executions.get(name) or ExecutionTotals.empty(name),
        )
        for name in [*calls, *idle]
    }


async def by_agent(
    factory: SessionFactory,
    timeout_seconds: float,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
) -> AgentList:
    async with limited_transaction(factory, timeout_seconds) as session:
        rows = await _by_name(session, project_id, period, filters, "agent")
    return AgentList(data=[AgentRow(agent_name=name, **fields) for name, fields in rows.items()])


async def by_workflow(
    factory: SessionFactory,
    timeout_seconds: float,
    project_id: uuid.UUID,
    period: TimeRange,
    filters: Filters,
) -> WorkflowList:
    async with limited_transaction(factory, timeout_seconds) as session:
        rows = await _by_name(session, project_id, period, filters, "workflow")
        agents = await agents_by_workflow(session, project_id, period, filters)
    return WorkflowList(
        data=[
            WorkflowRow(workflow_name=name, agents=agents.get(name, []), **fields)
            for name, fields in rows.items()
        ]
    )
