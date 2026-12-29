"""SQL for the project tables. Every function runs inside the caller's transaction."""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.projects.models import ProjectRow

# The only workspace of the MVP, created by the first migration (ADR 0007).
DEFAULT_WORKSPACE_ID = uuid.UUID("00000000-0000-7000-8000-000000000001")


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
