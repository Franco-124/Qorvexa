"""Loads the price catalogs shipped with the backend (DATA_MODEL §5). No network access."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, StringConstraints
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionFactory
from app.core.errors import ApiError
from app.pricing import service
from app.pricing.schemas import PriceCreate, to_record

logger = logging.getLogger("qorvexa.pricing")

CATALOGS_DIR = Path(__file__).parent / "catalogs"
LOAD_TIMEOUT_SECONDS = 15.0
RETRY_SECONDS = 15.0


class Catalog(BaseModel):
    version: Annotated[str, StringConstraints(pattern=r"^\d{4}\.\d{1,2}\.\d{1,4}$")]
    prices: list[PriceCreate]


def _release_order(catalog: Catalog) -> tuple[int, ...]:
    return tuple(int(part) for part in catalog.version.split("."))


def bundled_catalogs() -> list[Catalog]:
    """The catalogs in ``catalogs/<version>.json``, oldest first."""
    files = CATALOGS_DIR.glob("*.json")
    return sorted((Catalog.model_validate_json(f.read_bytes()) for f in files), key=_release_order)


async def load(factory: SessionFactory, catalog: Catalog) -> None:
    """Load ``catalog`` unless its version is already in the database."""
    prices = [(to_record(entry), entry.source) for entry in catalog.prices]
    file = f"app/pricing/{CATALOGS_DIR.name}/{catalog.version}.json"
    inserted = await service.load_catalog(factory, catalog.version, file, prices)
    if inserted is not None:
        skipped = len(prices) - inserted
        logger.info(
            "pricing_catalog_loaded",
            extra={"version": catalog.version, "inserted": inserted, "skipped": skipped},
        )


async def _try_load(factory: SessionFactory, catalogs: list[Catalog]) -> bool:
    try:
        async with asyncio.timeout(LOAD_TIMEOUT_SECONDS):
            for catalog in catalogs:
                await load(factory, catalog)
    except (ApiError, SQLAlchemyError, OSError) as exc:  # TimeoutError is an OSError
        # Only the type: driver messages can carry the host and user of the connection URL.
        logger.warning("pricing_catalog_not_loaded", extra={"error_type": type(exc).__name__})
        return False
    return True


async def _retry(factory: SessionFactory, catalogs: list[Catalog]) -> None:
    while True:
        await asyncio.sleep(RETRY_SECONDS)
        if await _try_load(factory, catalogs):
            return


@asynccontextmanager
async def catalogs_loaded(factory: SessionFactory) -> AsyncIterator[None]:
    """Load the bundled catalogs before serving; keep trying meanwhile if the database is down."""
    catalogs = bundled_catalogs()
    if await _try_load(factory, catalogs):
        yield
        return
    retry = asyncio.create_task(_retry(factory, catalogs))
    try:
        yield
    finally:
        retry.cancel()
        with suppress(asyncio.CancelledError):
            await retry
