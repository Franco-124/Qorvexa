"""Project rules: slugs, uniqueness, and settings (DATA_MODEL §3)."""

import re
import unicodedata
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionFactory, transaction
from app.core.errors import ApiError, ErrorCode, ErrorDetail
from app.core.ids import uuid7
from app.projects import repository
from app.projects.models import ProjectRow

MAX_SLUG_LENGTH = 64
_SLUG_CONSTRAINT = "uq_projects_workspace_slug_live"


@dataclass(frozen=True)
class Project:
    id: uuid.UUID
    name: str
    slug: str
    content_capture_enabled: bool
    retention_days: int | None
    created_at: datetime
    updated_at: datetime

    def effective_retention_days(self, default: int) -> int:
        """The project's own retention, or the instance ``default``. ``0`` keeps data forever."""
        return default if self.retention_days is None else self.retention_days


def slugify(name: str) -> str:
    """``name`` as a slug: accents dropped, other characters to hyphens. Can be empty."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug[:MAX_SLUG_LENGTH].rstrip("-")


def _to_project(row: ProjectRow) -> Project:
    return Project(
        id=row.id,
        name=row.name,
        slug=row.slug,
        content_capture_enabled=row.content_capture_enabled,
        retention_days=row.retention_days,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@asynccontextmanager
async def _unique_slug(factory: SessionFactory) -> AsyncIterator[AsyncSession]:
    """A transaction that turns a violation of the slug's unique index into ``409``.

    The index decides, not a previous read, so concurrent requests cannot both win.
    """
    try:
        async with transaction(factory) as session:
            yield session
    except IntegrityError as exc:
        if _SLUG_CONSTRAINT not in str(exc.orig):
            raise
        raise ApiError(
            ErrorCode.CONFLICT,
            "Another project already uses this slug.",
            [ErrorDetail(field="slug", issue="already in use")],
        ) from None


async def create_project(
    factory: SessionFactory,
    *,
    name: str,
    slug: str | None,
    content_capture_enabled: bool,
    retention_days: int | None,
    now: datetime,
) -> Project:
    """Create a project. Without ``slug``, it is derived from ``name``."""
    slug = slug or slugify(name)
    if not slug:
        raise ApiError(
            ErrorCode.VALIDATION_ERROR,
            "Request validation failed.",
            [ErrorDetail(field="slug", issue="cannot be generated from this name; send one")],
        )
    async with _unique_slug(factory) as session:
        row = await repository.insert_project(
            session,
            uuid7(),
            name=name,
            slug=slug,
            content_capture_enabled=content_capture_enabled,
            retention_days=retention_days,
            now=now,
        )
    return _to_project(row)
