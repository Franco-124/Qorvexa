"""Helpers for tests that need a real PostgreSQL. Each one works in a throwaway database."""

import asyncio
import os
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

TEST_DATABASE_URL = os.environ.get("QORVEXA_TEST_DATABASE_URL")
BACKEND_DIR = Path(__file__).resolve().parents[1]


async def _execute_autocommit(url: str, statement: str) -> None:
    engine = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            await connection.execute(text(statement))
    finally:
        await engine.dispose()


@contextmanager
def temporary_database(server_url: str) -> Iterator[str]:
    """Create an empty database next to ``server_url``; drop it afterwards.

    The database named in ``server_url`` is only used to connect, never modified.
    """
    name = f"qorvexa_test_{uuid.uuid4().hex[:12]}"
    asyncio.run(_execute_autocommit(server_url, f'CREATE DATABASE "{name}"'))
    try:
        yield make_url(server_url).set(database=name).render_as_string(hide_password=False)
    finally:
        asyncio.run(_execute_autocommit(server_url, f'DROP DATABASE "{name}" WITH (FORCE)'))


def alembic_config(database_url: str) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["database_url"] = database_url
    return config


async def insert_row(connection: AsyncConnection, table: str, values: Mapping[str, object]) -> None:
    """Insert one row. ``table`` and the column names come from the test, never from input."""
    columns = ", ".join(values)
    placeholders = ", ".join(f":{name}" for name in values)
    statement = f"INSERT INTO {table} ({columns}) VALUES ({placeholders})"  # noqa: S608
    await connection.execute(text(statement), dict(values))
