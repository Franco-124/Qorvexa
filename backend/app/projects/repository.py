"""SQL for the project tables. Every function runs inside the caller's transaction."""

import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.projects.models import ProjectRow

# The only workspace of the MVP, created by the first migration (ADR 0007).
DEFAULT_WORKSPACE_ID = uuid.UUID("00000000-0000-7000-8000-000000000001")

# Every statement on projects is limited to the live ones of the workspace.
_LIVE = (ProjectRow.workspace_id == DEFAULT_WORKSPACE_ID, ProjectRow.deleted_at.is_(None))


async def insert_project(
    session: AsyncSession,
    project_id: uuid.UUID,
    *,
    name: str,
    slug: str,
    content_capture_enabled: bool,
    retention_days: int | None,
    now: datetime,
) -> ProjectRow:
    row = ProjectRow(
        id=project_id,
        workspace_id=DEFAULT_WORKSPACE_ID,
        name=name,
        slug=slug,
        content_capture_enabled=content_capture_enabled,
        retention_days=retention_days,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    await session.flush()
    return row


async def list_projects(session: AsyncSession) -> Sequence[ProjectRow]:
    statement = (
        select(ProjectRow).where(*_LIVE).order_by(func.lower(ProjectRow.name), ProjectRow.id)
    )
    return (await session.scalars(statement)).all()


async def get_project(session: AsyncSession, project_id: uuid.UUID) -> ProjectRow | None:
    return await session.scalar(select(ProjectRow).where(ProjectRow.id == project_id, *_LIVE))


async def lock_project(session: AsyncSession, project_id: uuid.UUID) -> ProjectRow | None:
    """A live project that cannot be deleted until the transaction ends."""
    return await session.scalar(
        select(ProjectRow).where(ProjectRow.id == project_id, *_LIVE).with_for_update(read=True)
    )


async def update_project(
    session: AsyncSession, project_id: uuid.UUID, values: Mapping[str, object]
) -> ProjectRow | None:
    """Set ``values`` on a live project and return it, or ``None`` if there is none."""
    statement = (
        update(ProjectRow)
        .where(ProjectRow.id == project_id, *_LIVE)
        .values(dict(values))
        .returning(ProjectRow)
        .execution_options(synchronize_session=False)
    )
    return (await session.scalars(statement)).one_or_none()


async def list_stored_projects(session: AsyncSession) -> Sequence[ProjectRow]:
    """Every project that still has a row, deleted ones included."""
    return (await session.scalars(select(ProjectRow).order_by(ProjectRow.id))).all()


async def remove_deleted_project(session: AsyncSession, project_id: uuid.UUID) -> None:
    await session.execute(
        delete(ProjectRow).where(ProjectRow.id == project_id, ProjectRow.deleted_at.is_not(None))
    )
