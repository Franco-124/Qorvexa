import asyncio
import os
import subprocess
import sys

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.db import BACKEND_DIR, alembic_config, temporary_database

EXPECTED_TABLES = {
    "users",
    "sessions",
    "workspaces",
    "projects",
    "api_keys",
    "pricing_catalog_versions",
    "pricing_records",
    "traces",
    "spans",
    "span_events",
}


async def _fetch_scalars(url: str, query: str) -> list[object]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            return list((await connection.execute(text(query))).scalars())
    finally:
        await engine.dispose()


def test_upgrade_from_empty_creates_the_schema(server_database_url: str) -> None:
    with temporary_database(server_database_url) as url:
        command.upgrade(alembic_config(url), "head")

        tables = asyncio.run(
            _fetch_scalars(url, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        extensions = asyncio.run(_fetch_scalars(url, "SELECT extname FROM pg_extension"))
        revision = asyncio.run(_fetch_scalars(url, "SELECT version_num FROM alembic_version"))

    assert set(tables) >= EXPECTED_TABLES
    assert {"citext", "btree_gist"} <= set(extensions)
    assert revision == ["0002"]


def test_upgrade_creates_exactly_one_default_workspace(server_database_url: str) -> None:
    with temporary_database(server_database_url) as url:
        command.upgrade(alembic_config(url), "head")
        names = asyncio.run(_fetch_scalars(url, "SELECT name FROM workspaces"))

    assert names == ["Default"]


def test_upgrade_twice_is_a_no_op(server_database_url: str) -> None:
    with temporary_database(server_database_url) as url:
        command.upgrade(alembic_config(url), "head")
        command.upgrade(alembic_config(url), "head")
        names = asyncio.run(_fetch_scalars(url, "SELECT name FROM workspaces"))

    assert names == ["Default"]


def test_replicas_can_upgrade_at_the_same_time(server_database_url: str) -> None:
    with temporary_database(server_database_url) as url:
        environment = {**os.environ, "QORVEXA_DATABASE_URL": url}
        replicas = [
            subprocess.Popen(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                cwd=BACKEND_DIR,
                env=environment,
                stderr=subprocess.PIPE,
                text=True,
            )
            for _ in range(3)
        ]
        errors = [replica.communicate(timeout=30)[1] for replica in replicas]

        assert [replica.returncode for replica in replicas] == [0, 0, 0], errors


def test_migrations_are_forward_only(migrated_database_url: str) -> None:
    with pytest.raises(NotImplementedError, match="forward-only"):
        command.downgrade(alembic_config(migrated_database_url), "base")
