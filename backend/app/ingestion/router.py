"""HTTP endpoints that receive telemetry (API_CONTRACTS §6)."""

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app.auth.dependencies import AppSettings, CurrentIngestionKey, Factory
from app.core.body import read_json_body
from app.core.database import SessionFactory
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
    request: Request, key: CurrentIngestionKey, factory: Factory, settings: AppSettings
) -> IngestResult:
    now = datetime.now(UTC)
    batch = parse_batch(await read_json_body(request, settings.max_body_bytes), now)
    return await _store(factory, key, batch, now)


async def _store(
    factory: SessionFactory,
    key: CurrentIngestionKey,
    batch: ValidatedBatch,
    now: datetime,
) -> IngestResult:
    result = await ingest(factory, key.project_id, batch, now)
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
