"""Async database engine and the single way to run work in a transaction.

The schema is owned by the Alembic migrations in ``backend/migrations``.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg  # type: ignore[import-untyped]
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings
from app.core.errors import ApiError, ErrorCode

logger = logging.getLogger("qorvexa.database")

# Raised while connecting: refused or timed out, starting up, no free connection.
_CONNECTION_ERRORS = (
    OSError,
    PoolTimeoutError,
    asyncpg.CannotConnectNowError,
    asyncpg.TooManyConnectionsError,
)
_QUERY_CANCELED = "57014"  # SQLSTATE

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
    """Open a session in one transaction: commit when the block ends, roll back if it raises.

    When the database cannot be reached, the error becomes ``503``, so that clients retry.
    """
    try:
        async with factory.begin() as session:
            yield session
    except (*_CONNECTION_ERRORS, DBAPIError) as exc:
        if isinstance(exc, DBAPIError) and not exc.connection_invalidated:
            raise
        logger.warning("database_unavailable", extra={"error_type": type(exc).__name__})
        raise ApiError(ErrorCode.UNAVAILABLE, "Database unavailable.") from exc


@asynccontextmanager
async def limited_transaction(
    factory: SessionFactory, timeout_seconds: float
) -> AsyncIterator[AsyncSession]:
    """A transaction whose statements stop after the timeout: none can hold the database.

    Each run has its own plan. The driver prepares the statements, and from the sixth run PostgreSQL
    may use one plan for any project and period, which took five times longer on a million spans.
    """
    milliseconds = str(int(timeout_seconds * 1000))
    try:
        async with transaction(factory) as session:
            await session.execute(
                select(
                    func.set_config("statement_timeout", milliseconds, True),
                    func.set_config("plan_cache_mode", "force_custom_plan", True),
                )
            )
            yield session
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) != _QUERY_CANCELED:
            raise
        message = "The query took too long. Choose a shorter time range or add a filter."
        raise ApiError(ErrorCode.UNAVAILABLE, message) from exc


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
