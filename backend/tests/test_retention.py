"""Daily deletion of expired telemetry, deleted projects and dead sessions (DATA_MODEL §6)."""

import asyncio
import hashlib
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.database import create_session_factory
from app.retention import job, schedule
from app.retention.job import run_retention
from app.tracing.cleanup import delete_traces

pytestmark = pytest.mark.anyio

NOW = datetime.now(UTC)
TABLES = ("traces", "spans", "span_events", "api_keys", "projects")


@dataclass(frozen=True)
class Database:
    engine: AsyncEngine

    async def run(self, batch_size: int = 5000, default_days: int = 30) -> bool:
        factory = create_session_factory(self.engine)
        return await run_retention(self.engine, factory, default_days, NOW, batch_size)

    async def execute(self, statement: str, **params: object) -> list[tuple[object, ...]]:
        async with self.engine.begin() as connection:
            result = await connection.execute(text(statement), params)
            return [tuple(row) for row in result] if result.returns_rows else []

    async def project(self, retention: int | None = None, *, deleted: bool = False) -> uuid.UUID:
        project_id = uuid.uuid4()
        await self.execute(
            "INSERT INTO projects (id, workspace_id, name, slug, retention_days, deleted_at) "
            "VALUES (:id, '00000000-0000-7000-8000-000000000001', 'p', :slug, :days, :deleted)",
            id=project_id,
            slug=project_id.hex,
            days=retention,
            deleted=NOW if deleted else None,
        )
        await self.execute(
            "INSERT INTO api_keys (id, project_id, name, prefix, secret_hash) VALUES "
            "(gen_random_uuid(), :id, 'k', substr(:prefix, 1, 8), sha256(cast(:prefix AS bytea)))",
            id=project_id,
            prefix=project_id.hex,
        )
        return project_id

    async def trace(self, project_id: uuid.UUID, age_days: float) -> str:
        """A trace with one span and one event."""
        trace_id = uuid.uuid4().hex
        start = NOW - timedelta(days=age_days)
        await self.execute(
            "INSERT INTO traces (project_id, trace_id, status, start_time, end_time, duration_ms) "
            "VALUES (:project, :trace, 'success', :start, :start, 0)",
            project=project_id,
            trace=trace_id,
            start=start,
        )
        await self.execute(
            "INSERT INTO spans (project_id, span_id, trace_id, event_id, kind, name, status, "
            "start_time, end_time, duration_ms, sdk_name, sdk_version) VALUES (:project, :span, "
            ":trace, gen_random_uuid(), 'tool', 's', 'success', :start, :start, 0, 'x', '1')",
            project=project_id,
            trace=trace_id,
            span=uuid.uuid4().hex[:16],
            start=start,
        )
        await self.execute(
            "INSERT INTO span_events (project_id, event_id, trace_id, name, timestamp) "
            "VALUES (:project, gen_random_uuid(), :trace, 'e', :start)",
            project=project_id,
            trace=trace_id,
            start=start,
        )
        return trace_id

    async def counts(self, project_id: uuid.UUID) -> dict[str, int]:
        found = {}
        for table in TABLES:
            column = "id" if table == "projects" else "project_id"
            statement = f"SELECT count(*) FROM {table} WHERE {column} = :id"  # noqa: S608
            ((count,),) = await self.execute(statement, id=project_id)
            assert isinstance(count, int)
            found[table] = count
        return found


@pytest.fixture
async def database(migrated_database_url: str) -> AsyncIterator[Database]:
    engine = create_async_engine(migrated_database_url)
    yield Database(engine)
    await engine.dispose()


def _counts(telemetry: int, project: int = 1) -> dict[str, int]:
    return dict.fromkeys(TABLES[:3], telemetry) | dict.fromkeys(TABLES[3:], project)


async def test_only_data_older_than_the_retention_of_its_project_is_deleted(
    database: Database,
) -> None:
    default, short, forever = (
        await database.project(),
        await database.project(retention=2),
        await database.project(retention=0),
    )
    for project in (default, short, forever):
        for age in (1, 2.1, 29.9, 30.1, 400):
            await database.trace(project, age)

    assert await database.run(batch_size=2)

    assert await database.counts(default) == _counts(3)
    assert await database.counts(short) == _counts(1)
    assert await database.counts(forever) == _counts(5)


async def test_a_default_of_zero_keeps_everything(database: Database) -> None:
    project = await database.project()
    await database.trace(project, 4000)

    await database.run(default_days=0)

    assert await database.counts(project) == _counts(1)


async def test_deleted_projects_are_purged_completely(database: Database) -> None:
    deleted, live = await database.project(retention=0, deleted=True), await database.project()
    for project in (deleted, deleted, deleted, live):
        await database.trace(project, 0)

    await database.run(batch_size=2)

    assert await database.counts(deleted) == _counts(0, project=0)
    assert await database.counts(live) == _counts(1)


async def test_dead_sessions_are_removed(database: Database) -> None:
    user = uuid.uuid4()
    await database.execute(
        "INSERT INTO users (id, email, password_hash, is_admin, password_changed_at) "
        "VALUES (:id, :email, 'x', true, now())",
        id=user,
        email=f"{user.hex}@example.com",
    )
    ages = {"live": (1, 24), "idle": (13, 24), "expired": (1, -1)}  # hours: last seen, left
    for name, (seen, left) in ages.items():
        await database.execute(
            "INSERT INTO sessions (id, user_id, token_hash, created_at, last_seen_at, expires_at) "
            "VALUES (gen_random_uuid(), :user, :hash, :seen, :seen, :expires)",
            user=user,
            hash=hashlib.sha256(f"{name}{user.hex}".encode()).digest(),
            seen=NOW - timedelta(hours=seen),
            expires=NOW + timedelta(hours=left),
        )

    await database.run()

    left_over = await database.execute(
        "SELECT expires_at > :now FROM sessions WHERE user_id = :id", now=NOW, id=user
    )
    assert left_over == [(True,)]


async def test_a_second_process_does_nothing_while_one_runs(database: Database) -> None:
    project = await database.project()
    await database.trace(project, 31)

    async with database.engine.connect() as other:
        await other.execute(text("SELECT pg_advisory_lock(:key)"), {"key": job.LOCK_KEY})
        assert await database.run() is False
        assert await database.counts(project) == _counts(1)
        await other.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": job.LOCK_KEY})

    assert await database.run() is True
    assert await database.run() is True  # the lock was released
    assert await database.counts(project) == _counts(0)


async def test_a_failing_project_does_not_stop_the_others(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    projects = [await database.project(), await database.project()]
    for project in projects:
        await database.trace(project, 31)

    async def flaky(*args: object, **kwargs: object) -> int:
        if projects[0] in args:
            raise RuntimeError("boom")
        return await delete_traces(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(job, "delete_traces", flaky)
    await database.run()

    assert await database.counts(projects[0]) == _counts(1)
    assert await database.counts(projects[1]) == _counts(0)


async def test_the_schedule_survives_failures(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    repeated = asyncio.Event()

    async def failing(*_: object) -> bool:
        calls.append(1)
        if len(calls) == 3:
            repeated.set()
        raise RuntimeError("boom")

    monkeypatch.setattr(schedule, "run_retention", failing)
    task = asyncio.create_task(
        schedule.run_daily(database.engine, create_session_factory(database.engine), 30, 0, 0)
    )
    await asyncio.wait_for(repeated.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
