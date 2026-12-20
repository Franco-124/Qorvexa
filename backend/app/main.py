"""Application factory. Run with ``uvicorn --factory app.main:create_app``."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core import health
from app.core.config import Settings
from app.core.database import create_engine
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.version import app_version

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Without ``settings``, they are read from the environment."""
    settings = settings or Settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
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
    app.state.engine = engine
    register_error_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.public_router)
    app.include_router(health.api_router, prefix=API_PREFIX)
    return app
