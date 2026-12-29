"""Project API keys: the credential of the ingestion realm (ADR 0006).

``auth`` owns the ``api_keys`` table. ``projects`` manages the keys through this module, and must
clear the cache once a revocation commits.
"""

import hmac
import re
import secrets
import string
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import repository
from app.auth.models import ApiKeyRow
from app.auth.tokens import hash_token
from app.core.database import SessionFactory, transaction
from app.core.errors import ApiError, ErrorCode

INVALID_API_KEY = "Invalid API key."
CACHE_TTL = timedelta(seconds=60)
# last_used_at is written at most this often per key.
TOUCH_INTERVAL = timedelta(minutes=1)

_ALPHABET = string.ascii_letters + string.digits
_PREFIX_LENGTH = 8
_SECRET_LENGTH = 43  # 43 base62 characters carry 256 bits
_KEY_PATTERN = re.compile(
    rf"qvx_([A-Za-z0-9]{{{_PREFIX_LENGTH}}})_[A-Za-z0-9]{{{_SECRET_LENGTH}}}", re.ASCII
)


@dataclass(frozen=True)
class NewApiKey:
    """A key that was just generated. ``secret`` is the full key; it is shown once."""

    prefix: str
    secret: str = field(repr=False)


@dataclass(frozen=True)
class ApiKey:
    """What can be shown about a key after its creation."""

    id: uuid.UUID
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


@dataclass(frozen=True)
class IngestionKey:
    """A verified key. ``project_id`` is the only project its requests can write to."""

    key_id: uuid.UUID
    project_id: uuid.UUID


class ApiKeyCache:
    """Verified keys by hash, for ``CACHE_TTL``. In-process, like the backend itself.

    Only valid keys are stored, so clients cannot grow it with invalid ones.
    """

    def __init__(self) -> None:
        self._entries: dict[bytes, tuple[IngestionKey, datetime]] = {}
        self.generation = 0

    def get(self, key_hash: bytes, now: datetime) -> IngestionKey | None:
        entry = self._entries.get(key_hash)
        return entry[0] if entry is not None and now < entry[1] else None

    def put(self, key_hash: bytes, key: IngestionKey, now: datetime, generation: int) -> None:
        """Store ``key``, unless the cache was cleared since ``generation`` was read."""
        if generation == self.generation:
            self._entries[key_hash] = (key, now + CACHE_TTL)

    def clear(self) -> None:
        """Forget every key. Lookups already in flight cannot store their result either."""
        self._entries = {}
        self.generation += 1


def _random_text(length: int) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def new_api_key() -> NewApiKey:
    prefix = _random_text(_PREFIX_LENGTH)
    return NewApiKey(prefix=prefix, secret=f"qvx_{prefix}_{_random_text(_SECRET_LENGTH)}")


async def verify_api_key(
    factory: SessionFactory, cache: ApiKeyCache, secret: str, now: datetime
) -> IngestionKey:
    """Return the live key for ``secret``, or raise ``401``. Every failure looks the same."""
    match = _KEY_PATTERN.fullmatch(secret)
    if match is None:
        raise ApiError(ErrorCode.UNAUTHENTICATED, INVALID_API_KEY)
    key_hash = hash_token(secret)
    cached = cache.get(key_hash, now)
    if cached is not None:
        return cached
    generation = cache.generation
    async with transaction(factory) as session:
        row = await repository.find_live_api_key(session, match.group(1))
        if row is None or not hmac.compare_digest(row.secret_hash, key_hash):
            raise ApiError(ErrorCode.UNAUTHENTICATED, INVALID_API_KEY)
        if row.last_used_at is None or now - row.last_used_at >= TOUCH_INTERVAL:
            await repository.touch_api_key(session, row.id, now)
    key = IngestionKey(key_id=row.id, project_id=row.project_id)
    cache.put(key_hash, key, now, generation)
    return key


def _to_api_key(row: ApiKeyRow) -> ApiKey:
    return ApiKey(
        id=row.id,
        name=row.name,
        prefix=row.prefix,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
    )


async def create_key(
    session: AsyncSession, project_id: uuid.UUID, name: str, now: datetime
) -> tuple[ApiKey, str]:
    """Create a key in the caller's transaction. Returns it with the full key, only this time."""
    new = new_api_key()
    row = await repository.insert_api_key(
        session, project_id, name, new.prefix, hash_token(new.secret), now
    )
    return _to_api_key(row), new.secret


async def list_keys(session: AsyncSession, project_id: uuid.UUID) -> list[ApiKey]:
    return [_to_api_key(row) for row in await repository.list_api_keys(session, project_id)]


async def revoke_key(
    session: AsyncSession, project_id: uuid.UUID, key_id: uuid.UUID, now: datetime
) -> None:
    """Revoke one key in the caller's transaction, or raise ``404``."""
    if not await repository.revoke_api_key(session, project_id, key_id, now):
        raise ApiError(ErrorCode.NOT_FOUND, "API key not found.")


async def revoke_project_keys(session: AsyncSession, project_id: uuid.UUID, now: datetime) -> None:
    """Revoke every key of a project in the caller's transaction."""
    await repository.revoke_project_api_keys(session, project_id, now)


async def delete_project_keys(session: AsyncSession, project_id: uuid.UUID) -> None:
    """Forget the keys of a project that is being purged, in the caller's transaction."""
    await repository.delete_project_api_keys(session, project_id)
