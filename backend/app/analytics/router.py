"""``/api/v1/analytics`` (API_CONTRACTS §8). HTTP only: rules live in ``app.analytics.service``."""

from fastapi import APIRouter

from app.analytics import series, service
from app.analytics.intervals import Interval
from app.analytics.overview import Overview
from app.analytics.overview import overview as read_overview
from app.analytics.schemas import AgentList, ModelList, WorkflowList
from app.analytics.series_schemas import CostSeries, ErrorSeries, LatencySeries
from app.auth.dependencies import AppSettings, Factory
from app.core.query import CommonFilters, SelectedRange
from app.projects.dependencies import SelectedProject
from app.tracing.aggregates import GroupBy

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/models")
async def models(
    project_id: SelectedProject,
    period: SelectedRange,
    filters: CommonFilters,
    factory: Factory,
    settings: AppSettings,
) -> ModelList:
    timeout = settings.analytics_timeout_seconds
    return await service.by_model(factory, timeout, project_id, period, filters)


@router.get("/agents")
async def agents(
    project_id: SelectedProject,
    period: SelectedRange,
    filters: CommonFilters,
    factory: Factory,
    settings: AppSettings,
) -> AgentList:
    timeout = settings.analytics_timeout_seconds
    return await service.by_agent(factory, timeout, project_id, period, filters)


@router.get("/workflows")
async def workflows(
    project_id: SelectedProject,
    period: SelectedRange,
    filters: CommonFilters,
    factory: Factory,
    settings: AppSettings,
) -> WorkflowList:
    timeout = settings.analytics_timeout_seconds
    return await service.by_workflow(factory, timeout, project_id, period, filters)


@router.get("/costs")
async def costs(
    project_id: SelectedProject,
    period: SelectedRange,
    filters: CommonFilters,
    factory: Factory,
    settings: AppSettings,
    interval: Interval | None = None,
    group_by: GroupBy | None = None,
) -> CostSeries:
    timeout = settings.analytics_timeout_seconds
    return await series.costs(factory, timeout, project_id, period, filters, interval, group_by)


@router.get("/latency")
async def latency(
    project_id: SelectedProject,
    period: SelectedRange,
    filters: CommonFilters,
    factory: Factory,
    settings: AppSettings,
    interval: Interval | None = None,
) -> LatencySeries:
    timeout = settings.analytics_timeout_seconds
    return await series.latency(factory, timeout, project_id, period, filters, interval)


@router.get("/errors")
async def errors(
    project_id: SelectedProject,
    period: SelectedRange,
    filters: CommonFilters,
    factory: Factory,
    settings: AppSettings,
    interval: Interval | None = None,
) -> ErrorSeries:
    timeout = settings.analytics_timeout_seconds
    return await series.errors(factory, timeout, project_id, period, filters, interval)


@router.get("/overview")
async def overview(
    project_id: SelectedProject,
    period: SelectedRange,
    filters: CommonFilters,
    factory: Factory,
    settings: AppSettings,
    interval: Interval | None = None,
) -> Overview:
    timeout = settings.analytics_timeout_seconds
    return await read_overview(factory, timeout, project_id, period, filters, interval)
