"""``/api/v1/projects`` (API_CONTRACTS §4). HTTP only: rules live in ``app.projects.service``."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StrictBool, StringConstraints

from app.auth.dependencies import AppSettings, Factory, current_admin
from app.core.config import MAX_RETENTION_DAYS, Settings
from app.core.timestamps import UtcTimestamp
from app.projects import service

router = APIRouter(prefix="/projects", tags=["projects"], dependencies=[Depends(current_admin)])

# Control characters are refused: PostgreSQL cannot store NUL, and the rest only break displays.
ProjectName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]*$"
    ),
]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
RetentionDays = Annotated[int, Field(strict=True, ge=0, le=MAX_RETENTION_DAYS)]


class ProjectCreate(BaseModel):
    name: ProjectName
    slug: Slug | None = None
    content_capture_enabled: StrictBool = False
    retention_days: RetentionDays | None = None


class ProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    content_capture_enabled: bool
    retention_days: int | None
    effective_retention_days: int
    created_at: UtcTimestamp
    updated_at: UtcTimestamp


def _to_out(project: service.Project, settings: Settings) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        name=project.name,
        slug=project.slug,
        content_capture_enabled=project.content_capture_enabled,
        retention_days=project.retention_days,
        effective_retention_days=project.effective_retention_days(settings.retention_days),
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.post("", status_code=201)
async def create_project(
    body: ProjectCreate, factory: Factory, settings: AppSettings
) -> ProjectOut:
    project = await service.create_project(
        factory,
        name=body.name,
        slug=body.slug,
        content_capture_enabled=body.content_capture_enabled,
        retention_days=body.retention_days,
        now=datetime.now(UTC),
    )
    return _to_out(project, settings)
