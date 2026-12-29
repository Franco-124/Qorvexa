"""``/api/v1/traces`` (API_CONTRACTS §7). HTTP only: rules live in ``app.tracing.service``."""

from fastapi import APIRouter

from app.auth.dependencies import Factory
from app.core.pagination import DEFAULT_PAGE_LIMIT, PageLimit
from app.core.query import CommonFilters, SelectedRange
from app.projects.dependencies import SelectedProject
from app.tracing import service
from app.tracing.schemas import TraceDetail, TracePage
from app.tracing.span_schemas import TraceSpans

router = APIRouter(prefix="/traces", tags=["traces"])


@router.get("")
async def list_traces(
    project_id: SelectedProject,
    period: SelectedRange,
    filters: CommonFilters,
    factory: Factory,
    sort: service.TraceSort = "-start_time",
    cursor: str | None = None,
    limit: PageLimit = DEFAULT_PAGE_LIMIT,
) -> TracePage:
    return await service.list_traces(factory, project_id, period, filters, sort, cursor, limit)


@router.get("/{trace_id}")
async def get_trace(trace_id: str, project_id: SelectedProject, factory: Factory) -> TraceDetail:
    return await service.get_trace(factory, project_id, trace_id)


@router.get("/{trace_id}/spans")
async def get_spans(trace_id: str, project_id: SelectedProject, factory: Factory) -> TraceSpans:
    return await service.get_spans(factory, project_id, trace_id)
