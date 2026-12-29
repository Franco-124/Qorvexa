"""Runs the retention job inside the backend process, once a day (ADR 0010)."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.database import SessionFactory
from app.retention.job import run_retention

logger = logging.getLogger("qorvexa.retention")

# The first run waits for the start to settle. A restart only brings the next run forward.
FIRST_RUN_SECONDS = 60
INTERVAL_SECONDS = 24 * 60 * 60


async def run_daily(
    engine: AsyncEngine,
    factory: SessionFactory,
    default_days: int,
    first_run_seconds: float = FIRST_RUN_SECONDS,
    interval_seconds: float = INTERVAL_SECONDS,
) -> None:
    """Run until cancelled. A failed run is logged and tried again at the next interval."""
    await asyncio.sleep(first_run_seconds)
    while True:
        try:
            completed = await run_retention(engine, factory, default_days, datetime.now(UTC))
            logger.info("retention_completed" if completed else "retention_skipped")
        except Exception as exc:
            logger.error("retention_failed", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(interval_seconds)


@asynccontextmanager
async def running_daily(
    engine: AsyncEngine, factory: SessionFactory, default_days: int
) -> AsyncIterator[None]:
    """Run the job in the background, and stop it on exit."""
    task = asyncio.create_task(run_daily(engine, factory, default_days), name="retention")
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
