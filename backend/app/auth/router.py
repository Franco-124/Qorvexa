"""``/api/v1/auth/*`` (API_CONTRACTS §3). HTTP only: rules live in ``app.auth.service``."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.auth import service
from app.auth.bootstrap import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.auth.dependencies import (
    SESSION_COOKIE,
    CurrentAdmin,
    get_login_limiter,
    get_session_factory,
    get_settings,
)
from app.auth.rate_limit import SlidingWindowLimiter
from app.core.config import Settings
from app.core.database import SessionFactory
from app.core.errors import ApiError, ErrorCode

router = APIRouter(prefix="/auth", tags=["auth"])

Factory = Annotated[SessionFactory, Depends(get_session_factory)]
AppSettings = Annotated[Settings, Depends(get_settings)]


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)


class Me(BaseModel):
    id: str
    email: str
    is_admin: bool


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(service.ABSOLUTE_LIFETIME.total_seconds()),
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.public_url.scheme == "https",
    )


@router.post("/login", status_code=204)
async def login(
    body: LoginRequest,
    request: Request,
    factory: Factory,
    settings: AppSettings,
    limiter: Annotated[SlidingWindowLimiter, Depends(get_login_limiter)],
) -> Response:
    client = request.client.host if request.client else "unknown"
    wait = limiter.hit_all([f"ip:{client}", f"email:{body.email.lower()}"])
    if wait is not None:
        raise ApiError(
            ErrorCode.RATE_LIMITED,
            "Too many login attempts. Try again later.",
            headers={"Retry-After": str(wait)},
        )
    token = await service.login(factory, body.email, body.password, datetime.now(UTC))
    response = Response(status_code=204)
    _set_session_cookie(response, token, settings)
    return response


@router.post("/logout", status_code=204)
async def logout(admin: CurrentAdmin, factory: Factory) -> Response:
    await service.logout(factory, admin, datetime.now(UTC))
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax")
    return response


@router.get("/me")
async def me(admin: CurrentAdmin) -> Me:
    return Me(id=str(admin.user_id), email=admin.email, is_admin=admin.is_admin)


@router.post("/password", status_code=204)
async def change_password(
    body: PasswordChangeRequest, admin: CurrentAdmin, factory: Factory, settings: AppSettings
) -> Response:
    token = await service.change_password(
        factory, admin, body.current_password, body.new_password, datetime.now(UTC)
    )
    response = Response(status_code=204)
    _set_session_cookie(response, token, settings)
    return response
