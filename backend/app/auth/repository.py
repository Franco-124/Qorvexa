"""SQL for the auth tables. Every function runs inside the caller's transaction."""

import uuid
from datetime import datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import AdminSession, User
from app.core.ids import uuid7

# Serializes concurrent bootstraps (two replicas starting at once). Arbitrary, stable value.
_BOOTSTRAP_LOCK_KEY = 0x51_56_58_41  # "QVXA"


async def lock_admin_bootstrap(session: AsyncSession) -> None:
    """Hold a transaction-scoped advisory lock until the transaction ends."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _BOOTSTRAP_LOCK_KEY})


async def admin_exists(session: AsyncSession) -> bool:
    count = await session.scalar(select(func.count()).select_from(User).where(User.is_admin))
    return bool(count)


async def create_admin(
    session: AsyncSession, email: str, password_hash: str, now: datetime
) -> User:
    user = User(
        id=uuid7(),
        email=email,
        password_hash=password_hash,
        is_admin=True,
        password_changed_at=now,
        created_at=now,
    )
    session.add(user)
    await session.flush()
    return user


async def find_user_by_email(session: AsyncSession, email: str) -> User | None:
    # ``email`` is citext, so the comparison ignores case.
    return await session.scalar(select(User).where(User.email == email))


async def create_session(
    session: AsyncSession,
    user_id: uuid.UUID,
    token_hash: bytes,
    now: datetime,
    expires_at: datetime,
) -> AdminSession:
    row = AdminSession(
        id=uuid7(),
        user_id=user_id,
        token_hash=token_hash,
        created_at=now,
        last_seen_at=now,
        expires_at=expires_at,
    )
    session.add(row)
    await session.flush()
    return row


async def record_login(session: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    await session.execute(update(User).where(User.id == user_id).values(last_login_at=now))
