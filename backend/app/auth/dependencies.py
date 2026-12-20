"""FastAPI dependencies for the admin realm."""

from datetime import UTC, datetime
from typing import Annotated, cast

from fastapi import Depends, Request

from app.auth.rate_limit import SlidingWindowLimiter
from app.auth.service import AUTHENTICATION_REQUIRED, Admin, authenticate
from app.core.config import Settings
from app.core.database import SessionFactory
from app.core.errors import ApiError, ErrorCode

SESSION_COOKIE = "qorvexa_session"


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_session_factory(request: Request) -> SessionFactory:
    return cast(SessionFactory, request.app.state.session_factory)


def get_login_limiter(request: Request) -> SlidingWindowLimiter:
    return cast(SlidingWindowLimiter, request.app.state.login_limiter)


async def current_admin(
    request: Request, factory: Annotated[SessionFactory, Depends(get_session_factory)]
) -> Admin:
    """The admin of the session cookie. Other credentials, API keys included, are ignored."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError(ErrorCode.UNAUTHENTICATED, AUTHENTICATION_REQUIRED)
    return await authenticate(factory, token, datetime.now(UTC))


CurrentAdmin = Annotated[Admin, Depends(current_admin)]
