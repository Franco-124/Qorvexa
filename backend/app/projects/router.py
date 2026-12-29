"""``/api/v1/projects`` (API_CONTRACTS §4). HTTP only: rules live in ``app.projects.service``."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, TypedDict

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, StrictBool, StringConstraints

from app.auth.dependencies import AppSettings, Factory, KeyCache, current_admin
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


class ProjectPatch(TypedDict, total=False):
    """Only the keys the client sent are present. ``null`` is valid only for retention."""

    name: ProjectName
    slug: Slug
    content_capture_enabled: StrictBool
    retention_days: RetentionDays | None


class ProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    content_capture_enabled: bool
    retention_days: int | None
    effective_retention_days: int
    created_at: UtcTimestamp
    updated_at: UtcTimestamp


class ProjectList(BaseModel):
    data: list[ProjectOut]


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


@router.get("")
async def list_projects(factory: Factory, settings: AppSettings) -> ProjectList:
    projects = await service.list_projects(factory)
    return ProjectList(data=[_to_out(project, settings) for project in projects])


@router.get("/{project_id}")
async def get_project(project_id: uuid.UUID, factory: Factory, settings: AppSettings) -> ProjectOut:
    return _to_out(await service.get_project(factory, project_id), settings)


@router.patch("/{project_id}")
async def update_project(
    project_id: uuid.UUID, body: ProjectPatch, factory: Factory, settings: AppSettings
) -> ProjectOut:
    changes = service.ProjectChanges(**body)
    project = await service.update_project(factory, project_id, changes, datetime.now(UTC))
    return _to_out(project, settings)


@router.delete("/{project_id}", status_code=202)
async def delete_project(project_id: uuid.UUID, factory: Factory, cache: KeyCache) -> Response:
    await service.delete_project(factory, cache, project_id, datetime.now(UTC))
    return Response(status_code=202)
