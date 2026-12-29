"""Admin sessions: login, authentication, logout and password change (ADR 0006)."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache

import anyio

from app.auth import repository
from app.auth.passwords import hash_password, verify_password
from app.auth.tokens import hash_token, new_session_token
from app.core.database import SessionFactory, transaction
from app.core.errors import ApiError, ErrorCode, ErrorDetail

IDLE_TIMEOUT = timedelta(hours=12)
ABSOLUTE_LIFETIME = timedelta(days=7)
# last_seen_at is written at most this often, not on every request.
TOUCH_INTERVAL = timedelta(minutes=1)

INVALID_LOGIN = "Invalid email or password."
AUTHENTICATION_REQUIRED = "Authentication required."


@dataclass(frozen=True)
class Admin:
    """The authenticated admin and the session the request came with."""

    user_id: uuid.UUID
    email: str
    is_admin: bool
    session_id: uuid.UUID


@cache
def _dummy_hash() -> str:
    return hash_password("qorvexa-timing-equalizer")


async def _verify(password_hash: str | None, password: str) -> bool:
    # Unknown emails still pay for one verification, so timing does not reveal them.
    matches = await anyio.to_thread.run_sync(
        verify_password, password_hash or _dummy_hash(), password
    )
    return matches and password_hash is not None


async def login(factory: SessionFactory, email: str, password: str, now: datetime) -> str:
    """Return a new session token. Wrong email and wrong password fail the same way."""
    async with transaction(factory) as session:
        user = await repository.find_user_by_email(session, email)
        verified = await _verify(None if user is None else user.password_hash, password)
        if user is None or not verified:
            raise ApiError(ErrorCode.UNAUTHENTICATED, INVALID_LOGIN)
        token = new_session_token()
        await repository.create_session(
            session, user.id, hash_token(token), now, now + ABSOLUTE_LIFETIME
        )
        await repository.record_login(session, user.id, now)
    return token


async def authenticate(factory: SessionFactory, token: str, now: datetime) -> Admin:
    """Return the admin behind a live session token, or raise ``401``."""
    async with transaction(factory) as session:
        found = await repository.find_live_session(
            session, hash_token(token), now, now - IDLE_TIMEOUT
        )
        if found is None:
            raise ApiError(ErrorCode.UNAUTHENTICATED, AUTHENTICATION_REQUIRED)
        admin_session, user = found
        if now - admin_session.last_seen_at >= TOUCH_INTERVAL:
            await repository.touch_session(session, admin_session.id, now)
    return Admin(user.id, user.email, user.is_admin, admin_session.id)


async def logout(factory: SessionFactory, admin: Admin, now: datetime) -> None:
    async with transaction(factory) as session:
        await repository.revoke_session(session, admin.session_id, now)


async def change_password(
    factory: SessionFactory, admin: Admin, current: str, new: str, now: datetime
) -> str:
    """Set a new password, revoke every session and return a fresh token for this client."""
    async with transaction(factory) as session:
        user = await repository.get_user(session, admin.user_id)
        if user is None or not await _verify(user.password_hash, current):
            raise ApiError(
                ErrorCode.VALIDATION_ERROR,
                "Request validation failed.",
                [ErrorDetail(field="current_password", issue="is incorrect")],
            )
        new_hash = await anyio.to_thread.run_sync(hash_password, new)
        await repository.set_password(session, user.id, new_hash, now)
        await repository.revoke_user_sessions(session, user.id, now)
        token = new_session_token()
        await repository.create_session(
            session, user.id, hash_token(token), now, now + ABSOLUTE_LIFETIME
        )
    return token


async def delete_dead_sessions(factory: SessionFactory, now: datetime) -> None:
    """Remove revoked, expired and idle sessions. They already grant nothing."""
    async with transaction(factory) as session:
        await repository.delete_dead_sessions(session, now, now - IDLE_TIMEOUT)
