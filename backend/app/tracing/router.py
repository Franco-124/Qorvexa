"""``/api/v1/traces`` (API_CONTRACTS §7). HTTP only: rules live in ``app.tracing.service``."""

from fastapi import APIRouter

from app.auth.dependencies import Factory
from app.projects.dependencies import SelectedProject
from app.tracing import service
from app.tracing.schemas import TraceDetail

router = APIRouter(prefix="/traces", tags=["traces"])


@router.get("/{trace_id}")
async def get_trace(trace_id: str, project_id: SelectedProject, factory: Factory) -> TraceDetail:
    return await service.get_trace(factory, project_id, trace_id)
