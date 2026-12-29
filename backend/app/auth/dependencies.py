"""FastAPI dependencies for the admin and ingestion realms."""

from datetime import UTC, datetime
from typing import Annotated, cast

from fastapi import Depends, Request

from app.auth.api_keys import INVALID_API_KEY, ApiKeyCache, IngestionKey, verify_api_key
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


Factory = Annotated[SessionFactory, Depends(get_session_factory)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def get_login_limiter(request: Request) -> SlidingWindowLimiter:
    return cast(SlidingWindowLimiter, request.app.state.login_limiter)


def get_api_key_cache(request: Request) -> ApiKeyCache:
    return cast(ApiKeyCache, request.app.state.api_key_cache)


KeyCache = Annotated[ApiKeyCache, Depends(get_api_key_cache)]


CSRF_HEADER = "X-Qorvexa-CSRF"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_DEFAULT_PORTS = {"http": 80, "https": 443}


def public_origin(settings: Settings) -> str:
    """The ``Origin`` browsers send for the dashboard at ``QORVEXA_PUBLIC_URL``."""
    url = settings.public_url
    port = "" if url.port in (None, _DEFAULT_PORTS.get(url.scheme)) else f":{url.port}"
    return f"{url.scheme}://{url.host}{port}"


def _check_csrf(request: Request, settings: Settings) -> None:
    """State-changing admin requests need the CSRF header and, if sent, the dashboard Origin."""
    if request.method in _SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if request.headers.get(CSRF_HEADER) != "1" or (
        origin is not None and origin.lower() != public_origin(settings)
    ):
        raise ApiError(ErrorCode.FORBIDDEN, "Cross-site request rejected.")


async def current_admin(request: Request, factory: Factory, settings: AppSettings) -> Admin:
    """The admin of the session cookie, after the CSRF check for state changes.

    Only the cookie counts: other credentials, API keys included, are ignored.
    """
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError(ErrorCode.UNAUTHENTICATED, AUTHENTICATION_REQUIRED)
    admin = await authenticate(factory, token, datetime.now(UTC))
    _check_csrf(request, settings)
    return admin


CurrentAdmin = Annotated[Admin, Depends(current_admin)]


async def current_ingestion_key(
    request: Request, factory: Factory, cache: KeyCache
) -> IngestionKey:
    """The key of ``Authorization: Bearer``. Only that header counts: cookies are ignored."""
    scheme, _, secret = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        raise ApiError(ErrorCode.UNAUTHENTICATED, INVALID_API_KEY)
    return await verify_api_key(factory, cache, secret, datetime.now(UTC))


CurrentIngestionKey = Annotated[IngestionKey, Depends(current_ingestion_key)]
