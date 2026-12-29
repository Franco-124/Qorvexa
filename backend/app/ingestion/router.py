"""HTTP endpoints that receive telemetry (API_CONTRACTS §6)."""

import logging
from datetime import UTC, datetime
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from app.auth.api_keys import IngestionKey
from app.auth.dependencies import AppSettings, CurrentIngestionKey, Factory
from app.core.body import read_json_body
from app.core.config import Settings
from app.core.database import SessionFactory
from app.core.errors import ApiError, ErrorCode, ErrorDetail
from app.ingestion.rate_limit import TokenBuckets
from app.ingestion.service import IngestResult, ingest
from app.ingestion.validation import RejectionCode, ValidatedBatch, parse_batch

logger = logging.getLogger("qorvexa.ingestion")
router = APIRouter(prefix="/events", tags=["ingestion"])

# The body is read by hand to limit its size, so FastAPI cannot describe it.
_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "description": "Batch envelope, see docs/EVENT_SCHEMA.md.",
        "content": {"application/json": {"schema": {"type": "object"}}},
    }
}


async def limited_key(request: Request, key: CurrentIngestionKey) -> IngestionKey:
    """The verified key, or ``429``. Runs before the body is read."""
    wait = cast(TokenBuckets, request.app.state.ingest_limiter).take(key.key_id)
    if wait is not None:
        headers = {"Retry-After": str(wait)}
        raise ApiError(ErrorCode.RATE_LIMITED, "Too many requests.", headers=headers)
    return key


LimitedKey = Annotated[IngestionKey, Depends(limited_key)]


class RejectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    index: int
    event_id: str | None
    code: RejectionCode
    message: str


class IngestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    accepted: int
    duplicates: int
    rejected: list[RejectionOut]


@router.post("/batch", status_code=202, response_model=IngestOut, openapi_extra=_BODY)
async def ingest_batch(
    request: Request, key: LimitedKey, factory: Factory, settings: AppSettings
) -> IngestResult:
    now = datetime.now(UTC)
    batch = parse_batch(await read_json_body(request, settings.max_body_bytes), now)
    return await _store(factory, key, batch, now, settings)


@router.post("", status_code=202, response_model=IngestOut, openapi_extra=_BODY)
async def ingest_one(
    request: Request, key: LimitedKey, factory: Factory, settings: AppSettings
) -> IngestResult:
    now = datetime.now(UTC)
    batch = parse_batch(await read_json_body(request, settings.max_body_bytes), now)
    if len(batch.records) + len(batch.rejected) != 1:
        detail = ErrorDetail(field="records", issue="must hold exactly one record")
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Request validation failed.", [detail])
    return await _store(factory, key, batch, now, settings)


async def _store(
    factory: SessionFactory,
    key: IngestionKey,
    batch: ValidatedBatch,
    now: datetime,
    settings: Settings,
) -> IngestResult:
    result = await ingest(factory, key.project_id, batch, now, settings.max_content_chars)
    logger.info(
        "batch_ingested",
        extra={
            "project_id": str(key.project_id),
            "accepted": result.accepted,
            "duplicates": result.duplicates,
            "rejected": len(result.rejected),
        },
    )
    return result
