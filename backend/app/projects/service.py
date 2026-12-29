"""Project rules: slugs, settings, API keys and soft delete (DATA_MODEL §3 and §6.2)."""

import re
import unicodedata
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import TypedDict

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import api_keys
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
        return _effective_retention_days(self.retention_days, default)


@dataclass(frozen=True)
class StoredProject:
    """What the retention job needs to know. ``deleted`` projects wait to be purged."""

    id: uuid.UUID
    retention_days: int | None
    deleted: bool

    def effective_retention_days(self, default: int) -> int:
        return _effective_retention_days(self.retention_days, default)


def _effective_retention_days(own: int | None, default: int) -> int:
    """The project's own retention, or the instance ``default``. ``0`` keeps data forever."""
    return default if own is None else own


class ProjectChanges(TypedDict, total=False):
    """Fields to change. A missing key means "leave as is"."""

    name: str
    slug: str
    content_capture_enabled: bool
    retention_days: int | None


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


def _found(row: ProjectRow | None) -> Project:
    if row is None:
        raise ApiError(ErrorCode.NOT_FOUND, "Project not found.")
    return _to_project(row)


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


@asynccontextmanager
async def _revocation(
    factory: SessionFactory, cache: api_keys.ApiKeyCache
) -> AsyncIterator[AsyncSession]:
    """A transaction that revokes keys. The cache forgets them once it ends."""
    try:
        async with transaction(factory) as session:
            yield session
    finally:
        # Also when the request is cancelled: the commit may already have happened.
        cache.clear()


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


async def list_projects(factory: SessionFactory) -> list[Project]:
    async with transaction(factory) as session:
        return [_to_project(row) for row in await repository.list_projects(session)]


async def get_project(factory: SessionFactory, project_id: uuid.UUID) -> Project:
    async with transaction(factory) as session:
        return _found(await repository.get_project(session, project_id))


async def allows_content(session: AsyncSession, project_id: uuid.UUID) -> bool:
    """Whether captured prompts and completions may be stored (ADR 0008)."""
    row = await repository.get_project(session, project_id)
    return row is not None and row.content_capture_enabled


async def update_project(
    factory: SessionFactory, project_id: uuid.UUID, changes: ProjectChanges, now: datetime
) -> Project:
    if not changes:
        return await get_project(factory, project_id)
    async with _unique_slug(factory) as session:
        values = {**changes, "updated_at": now}
        return _found(await repository.update_project(session, project_id, values))


async def delete_project(
    factory: SessionFactory, cache: api_keys.ApiKeyCache, project_id: uuid.UUID, now: datetime
) -> None:
    """Hide the project and revoke its keys at once. The retention job purges its data."""
    async with _revocation(factory, cache) as session:
        values = {"deleted_at": now, "updated_at": now}
        _found(await repository.update_project(session, project_id, values))
        await api_keys.revoke_project_keys(session, project_id, now)


async def create_key(
    factory: SessionFactory, project_id: uuid.UUID, name: str, now: datetime
) -> tuple[api_keys.ApiKey, str]:
    """Create an API key. The second value is the full key, which cannot be read again."""
    async with transaction(factory) as session:
        # The lock makes a concurrent deletion wait, so that it also revokes this key.
        _found(await repository.lock_project(session, project_id))
        return await api_keys.create_key(session, project_id, name, now)


async def list_keys(factory: SessionFactory, project_id: uuid.UUID) -> list[api_keys.ApiKey]:
    async with transaction(factory) as session:
        _found(await repository.get_project(session, project_id))
        return await api_keys.list_keys(session, project_id)


async def revoke_key(
    factory: SessionFactory,
    cache: api_keys.ApiKeyCache,
    project_id: uuid.UUID,
    key_id: uuid.UUID,
    now: datetime,
) -> None:
    async with _revocation(factory, cache) as session:
        _found(await repository.get_project(session, project_id))
        await api_keys.revoke_key(session, project_id, key_id, now)


async def list_stored_projects(factory: SessionFactory) -> list[StoredProject]:
    """Live projects and the deleted ones that still have a row."""
    async with transaction(factory) as session:
        rows = await repository.list_stored_projects(session)
    return [StoredProject(row.id, row.retention_days, row.deleted_at is not None) for row in rows]


async def remove_project(session: AsyncSession, project_id: uuid.UUID) -> None:
    """Remove the row of a deleted project, once nothing references it."""
    await repository.remove_deleted_project(session, project_id)
