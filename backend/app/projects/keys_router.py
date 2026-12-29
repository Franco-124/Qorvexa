"""``/api/v1/projects/{project_id}/keys`` (API_CONTRACTS §5). HTTP only."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict

from app.auth.dependencies import Factory, KeyCache, current_admin
from app.core.text import DisplayName
from app.core.timestamps import UtcTimestamp
from app.projects import service

router = APIRouter(
    prefix="/projects/{project_id}/keys", tags=["api keys"], dependencies=[Depends(current_admin)]
)


class KeyCreate(BaseModel):
    name: DisplayName


class KeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    created_at: UtcTimestamp
    last_used_at: UtcTimestamp | None
    revoked_at: UtcTimestamp | None


class CreatedKeyOut(KeyOut):
    """The only response that carries the full key."""

    secret: str


class KeyList(BaseModel):
    data: list[KeyOut]


@router.post("", status_code=201)
async def create_key(
    project_id: uuid.UUID, body: KeyCreate, factory: Factory, response: Response
) -> CreatedKeyOut:
    key, secret = await service.create_key(factory, project_id, body.name, datetime.now(UTC))
    response.headers["Cache-Control"] = "no-store"
    return CreatedKeyOut(**KeyOut.model_validate(key).model_dump(), secret=secret)


@router.get("")
async def list_keys(project_id: uuid.UUID, factory: Factory) -> KeyList:
    keys = await service.list_keys(factory, project_id)
    return KeyList(data=[KeyOut.model_validate(key) for key in keys])


@router.delete("/{key_id}", status_code=204)
async def revoke_key(
    project_id: uuid.UUID, key_id: uuid.UUID, factory: Factory, cache: KeyCache
) -> Response:
    await service.revoke_key(factory, cache, project_id, key_id, datetime.now(UTC))
    return Response(status_code=204)
