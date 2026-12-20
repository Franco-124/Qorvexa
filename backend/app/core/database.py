"""Async database engine. Sessions and models arrive with the schema (P2-2)."""

import asyncio
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import Settings

logger = logging.getLogger("qorvexa.database")


def create_engine(settings: Settings) -> AsyncEngine:
    """Create the engine. It connects lazily, so the process starts without a database."""
    return create_async_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)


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
