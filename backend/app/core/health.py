"""Liveness and readiness endpoints (API_CONTRACTS §2)."""

from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.database import ping
from app.core.version import SUPPORTED_SCHEMA_VERSIONS, app_version

DATABASE_TIMEOUT_SECONDS = 2.0

Availability = Literal["ok", "unavailable"]

public_router = APIRouter(tags=["health"])
api_router = APIRouter(tags=["health"])


class Liveness(BaseModel):
    status: Literal["ok"]


class Readiness(BaseModel):
    status: Availability
    database: Availability
    version: str
    schema_versions: list[int]


def get_engine(request: Request) -> AsyncEngine:
    return cast(AsyncEngine, request.app.state.engine)


@public_router.get("/health")
async def liveness() -> Liveness:
    """The process is up. Does not touch the database."""
    return Liveness(status="ok")


@api_router.get("/health", responses={503: {"model": Readiness}})
async def readiness(
    response: Response, engine: Annotated[AsyncEngine, Depends(get_engine)]
) -> Readiness:
    """The process is up and the database answers; ``503`` when it does not."""
    state: Availability = "ok" if await ping(engine, DATABASE_TIMEOUT_SECONDS) else "unavailable"
    if state == "unavailable":
        response.status_code = 503
    return Readiness(
        status=state,
        database=state,
        version=app_version(),
        schema_versions=list(SUPPORTED_SCHEMA_VERSIONS),
    )
