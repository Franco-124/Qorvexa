"""SQL for the auth tables. Every function runs inside the caller's transaction."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import AdminSession, ApiKeyRow, User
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


async def find_live_session(
    session: AsyncSession, token_hash: bytes, now: datetime, idle_since: datetime
) -> tuple[AdminSession, User] | None:
    """The session for ``token_hash`` if it is not revoked, expired, idle or older than the
    user's last password change."""
    statement = (
        select(AdminSession, User)
        .join(User, User.id == AdminSession.user_id)
        .where(
            AdminSession.token_hash == token_hash,
            AdminSession.revoked_at.is_(None),
            AdminSession.expires_at > now,
            AdminSession.last_seen_at > idle_since,
            AdminSession.created_at >= User.password_changed_at,
        )
    )
    row = (await session.execute(statement)).one_or_none()
    return None if row is None else (row[0], row[1])


async def touch_session(session: AsyncSession, session_id: uuid.UUID, now: datetime) -> None:
    await session.execute(
        update(AdminSession).where(AdminSession.id == session_id).values(last_seen_at=now)
    )


async def revoke_session(session: AsyncSession, session_id: uuid.UUID, now: datetime) -> None:
    await session.execute(
        update(AdminSession)
        .where(AdminSession.id == session_id, AdminSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def revoke_user_sessions(session: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    await session.execute(
        update(AdminSession)
        .where(AdminSession.user_id == user_id, AdminSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def record_login(session: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    await session.execute(update(User).where(User.id == user_id).values(last_login_at=now))


async def set_password(
    session: AsyncSession, user_id: uuid.UUID, password_hash: str, now: datetime
) -> None:
    await session.execute(
        update(User)
        .where(User.id == user_id)
        .values(password_hash=password_hash, password_changed_at=now)
    )


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await session.get(User, user_id)


async def find_live_api_key(session: AsyncSession, prefix: str) -> ApiKeyRow | None:
    return await session.scalar(
        select(ApiKeyRow).where(ApiKeyRow.prefix == prefix, ApiKeyRow.revoked_at.is_(None))
    )


async def touch_api_key(session: AsyncSession, key_id: uuid.UUID, now: datetime) -> None:
    await session.execute(update(ApiKeyRow).where(ApiKeyRow.id == key_id).values(last_used_at=now))


async def revoke_project_api_keys(
    session: AsyncSession, project_id: uuid.UUID, now: datetime
) -> None:
    await session.execute(
        update(ApiKeyRow)
        .where(ApiKeyRow.project_id == project_id, ApiKeyRow.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def insert_api_key(
    session: AsyncSession,
    project_id: uuid.UUID,
    name: str,
    prefix: str,
    secret_hash: bytes,
    now: datetime,
) -> ApiKeyRow:
    row = ApiKeyRow(
        id=uuid7(),
        project_id=project_id,
        name=name,
        prefix=prefix,
        secret_hash=secret_hash,
        created_at=now,
    )
    session.add(row)
    await session.flush()
    return row


async def list_api_keys(session: AsyncSession, project_id: uuid.UUID) -> Sequence[ApiKeyRow]:
    statement = (
        select(ApiKeyRow)
        .where(ApiKeyRow.project_id == project_id)
        .order_by(ApiKeyRow.created_at.desc(), ApiKeyRow.id.desc())
    )
    return (await session.scalars(statement)).all()


async def revoke_api_key(
    session: AsyncSession, project_id: uuid.UUID, key_id: uuid.UUID, now: datetime
) -> bool:
    """Revoke a key of the project, keeping an earlier date. ``False`` if there is no such key."""
    statement = (
        update(ApiKeyRow)
        .where(ApiKeyRow.project_id == project_id, ApiKeyRow.id == key_id)
        .values(revoked_at=func.coalesce(ApiKeyRow.revoked_at, now))
        .returning(ApiKeyRow.id)
    )
    return await session.scalar(statement) is not None


async def delete_project_api_keys(session: AsyncSession, project_id: uuid.UUID) -> None:
    await session.execute(delete(ApiKeyRow).where(ApiKeyRow.project_id == project_id))


async def delete_dead_sessions(session: AsyncSession, now: datetime, idle_since: datetime) -> None:
    """Delete the sessions that ``find_live_session`` can never return again."""
    await session.execute(
        delete(AdminSession).where(
            or_(
                AdminSession.revoked_at.is_not(None),
                AdminSession.expires_at <= now,
                AdminSession.last_seen_at <= idle_since,
            )
        )
    )
