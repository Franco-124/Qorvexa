"""Admin sessions: login, authentication, logout and password change (ADR 0006)."""

from datetime import datetime, timedelta
from functools import cache

import anyio

from app.auth import repository
from app.auth.passwords import hash_password, verify_password
from app.auth.tokens import hash_token, new_session_token
from app.core.database import SessionFactory, transaction
from app.core.errors import ApiError, ErrorCode

ABSOLUTE_LIFETIME = timedelta(days=7)

INVALID_LOGIN = "Invalid email or password."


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
