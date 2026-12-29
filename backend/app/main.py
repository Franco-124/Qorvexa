"""Application factory. Run with ``uvicorn --factory app.main:create_app``."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.analytics.router import router as analytics_router
from app.auth.api_keys import ApiKeyCache
from app.auth.rate_limit import SlidingWindowLimiter
from app.auth.router import router as auth_router
from app.core import health
from app.core.config import Settings
from app.core.database import create_engine, create_session_factory
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.version import app_version
from app.ingestion.rate_limit import TokenBuckets
from app.ingestion.router import router as ingestion_router
from app.pricing.catalog import catalogs_loaded
from app.pricing.router import router as pricing_router
from app.projects.keys_router import router as keys_router
from app.projects.router import router as projects_router
from app.retention.schedule import running_daily
from app.tracing.router import router as tracing_router

API_PREFIX = "/api/v1"
LOGIN_ATTEMPTS_PER_MINUTE = 5


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Without ``settings``, they are read from the environment."""
    settings = settings or Settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with (
            catalogs_loaded(session_factory),
            running_daily(engine, session_factory, settings.retention_days),
        ):
            yield
        await engine.dispose()

    app = FastAPI(
        title="Qorvexa",
        version=app_version(),
        openapi_url=f"{API_PREFIX}/openapi.json",
        # The interactive docs load scripts from a CDN; a self-hosted backend serves none.
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.login_limiter = SlidingWindowLimiter(LOGIN_ATTEMPTS_PER_MINUTE, 60)
    app.state.api_key_cache = ApiKeyCache()
    app.state.ingest_limiter = TokenBuckets(settings.ingest_rate_per_key)
    register_error_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.public_router)
    app.include_router(health.api_router, prefix=API_PREFIX)
    app.include_router(auth_router, prefix=API_PREFIX)
    app.include_router(projects_router, prefix=API_PREFIX)
    app.include_router(pricing_router, prefix=API_PREFIX)
    app.include_router(keys_router, prefix=API_PREFIX)
    app.include_router(ingestion_router, prefix=API_PREFIX)
    app.include_router(tracing_router, prefix=API_PREFIX)
    app.include_router(analytics_router, prefix=API_PREFIX)
    return app
