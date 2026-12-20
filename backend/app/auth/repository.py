"""SQL for the auth tables. Every function runs inside the caller's transaction."""

from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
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
