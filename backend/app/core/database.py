"""Async database engine and the single way to run work in a transaction.

The schema is owned by the Alembic migrations in ``backend/migrations``.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings

logger = logging.getLogger("qorvexa.database")

SessionFactory = async_sessionmaker[AsyncSession]


class Base(DeclarativeBase):
    """Base of the ORM models. Each module maps its own tables; migrations own the schema."""


def create_engine(settings: Settings) -> AsyncEngine:
    """Create the engine. It connects lazily, so the process starts without a database."""
    return create_async_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> SessionFactory:
    # Objects stay readable after commit: services return them once the transaction ends.
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def transaction(factory: SessionFactory) -> AsyncIterator[AsyncSession]:
    """Open a session in one transaction: commit when the block ends, roll back if it raises."""
    async with factory.begin() as session:
        yield session


async def ping(engine: AsyncEngine, timeout_seconds: float) -> bool:
    """Return whether the database answers ``SELECT 1`` within the timeout. Never raises."""
    try:
        async with asyncio.timeout(timeout_seconds), engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception as exc:
        # Only the type: driver messages can carry the host and user of the connection URL.
        logger.warning("database_unavailable", extra={"error_type": type(exc).__name__})
        return False
    return True
