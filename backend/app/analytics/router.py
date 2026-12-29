"""``/api/v1/analytics`` (API_CONTRACTS §8). HTTP only: rules live in ``app.analytics.service``."""

from fastapi import APIRouter

from app.analytics import service
from app.analytics.schemas import ModelList
from app.auth.dependencies import AppSettings, Factory
from app.core.query import CommonFilters, SelectedRange
from app.projects.dependencies import SelectedProject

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
