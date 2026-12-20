"""FastAPI dependencies for the admin realm."""

from typing import cast

from fastapi import Request

from app.core.config import Settings
from app.core.database import SessionFactory

SESSION_COOKIE = "qorvexa_session"


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_session_factory(request: Request) -> SessionFactory:
    return cast(SessionFactory, request.app.state.session_factory)
