"""One retention run: expired traces, deleted projects and dead sessions.

Work is split into short transactions, so an interrupted run keeps its progress and the next one
continues.
"""

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.auth.api_keys import delete_project_keys
from app.auth.service import delete_dead_sessions
from app.core.database import SessionFactory, transaction
from app.projects.service import StoredProject, list_stored_projects, remove_project
from app.tracing.cleanup import delete_traces

logger = logging.getLogger("qorvexa.retention")

LOCK_KEY = 0x51_56_58_52  # "QVXR". Arbitrary, stable value.
BATCH_SIZE = 5000


async def run_retention(
    engine: AsyncEngine,
    factory: SessionFactory,
    default_days: int,
    now: datetime,
    batch_size: int = BATCH_SIZE,
) -> bool:
    """Delete what is due. Return ``False``, without doing anything, if another run is active."""
    async with _exclusive(engine) as acquired:
        if not acquired:
            return False
        for project in await list_stored_projects(factory):
            try:
                await _clean_project(factory, project, default_days, now, batch_size)
            except Exception as exc:
                # Only the type: database messages can carry stored values.
                logger.error(
                    "retention_project_failed",
                    extra={"project_id": str(project.id), "error_type": type(exc).__name__},
                )
        await delete_dead_sessions(factory, now)
    return True


@asynccontextmanager
async def _exclusive(engine: AsyncEngine) -> AsyncIterator[bool]:
    """Hold a session-level advisory lock on its own connection, outside any transaction."""
    key = {"key": LOCK_KEY}
    async with engine.connect() as plain:
        connection = await plain.execution_options(isolation_level="AUTOCOMMIT")
        acquired = bool(await connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), key))
        try:
            yield acquired
        finally:
            if acquired:
                await connection.execute(text("SELECT pg_advisory_unlock(:key)"), key)


async def _clean_project(
    factory: SessionFactory,
    project: StoredProject,
    default_days: int,
    now: datetime,
    batch_size: int,
) -> None:
    days = project.effective_retention_days(default_days)
    if not project.deleted and days == 0:
        return
    before = None if project.deleted else now - timedelta(days=days)
    deleted = await _delete_in_batches(factory, project.id, before, batch_size)
    if project.deleted:
        async with transaction(factory) as session:
            await delete_project_keys(session, project.id)
            await remove_project(session, project.id)
    if deleted or project.deleted:
        logger.info(
            "retention_project_cleaned",
            extra={
                "project_id": str(project.id),
                "traces": deleted,
                "project_removed": project.deleted,
            },
        )


async def _delete_in_batches(
    factory: SessionFactory, project_id: uuid.UUID, before: datetime | None, batch_size: int
) -> int:
    total = 0
    while True:
        async with transaction(factory) as session:
            deleted = await delete_traces(session, project_id, before, batch_size)
        total += deleted
        if deleted < batch_size:
            return total
