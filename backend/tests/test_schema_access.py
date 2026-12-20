"""Constraints of the access and tenancy tables (DATA_MODEL §2-§3)."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.anyio

SHA256 = hashlib.sha256(b"test").digest()
NOW = datetime(2026, 12, 20, tzinfo=UTC)


async def _insert(connection: AsyncConnection, table: str, **values: object) -> uuid.UUID:
    values.setdefault("id", uuid.uuid4())
    columns = ", ".join(values)
    placeholders = ", ".join(f":{name}" for name in values)
    await connection.execute(
        text(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})"),  # noqa: S608
        values,
    )
    return uuid.UUID(str(values["id"]))


async def _default_workspace(connection: AsyncConnection) -> uuid.UUID:
    workspace_id = await connection.scalar(text("SELECT id FROM workspaces"))
    return uuid.UUID(str(workspace_id))


async def _user(connection: AsyncConnection, email: str = "admin@example.com") -> uuid.UUID:
    return await _insert(
        connection,
        "users",
        email=email,
        password_hash="not-a-real-hash",  # noqa: S106 - placeholder, never verified
        is_admin=True,
        password_changed_at=NOW,
    )


async def _project(connection: AsyncConnection, **values: object) -> uuid.UUID:
    if "workspace_id" not in values:
        values["workspace_id"] = await _default_workspace(connection)
    values.setdefault("name", "Support bot")
    values.setdefault("slug", "support-bot")
    return await _insert(connection, "projects", **values)


async def _api_key(connection: AsyncConnection, **values: object) -> uuid.UUID:
    if "project_id" not in values:
        values["project_id"] = await _project(connection)
    values.setdefault("name", "production-api")
    values.setdefault("prefix", "a1B2c3D4")
    values.setdefault("secret_hash", SHA256)
    return await _insert(connection, "api_keys", **values)


async def _session(connection: AsyncConnection, **values: object) -> uuid.UUID:
    values.setdefault("token_hash", SHA256)
    values.setdefault("expires_at", NOW + timedelta(days=7))
    return await _insert(connection, "sessions", **values)


async def test_user_email_is_unique_ignoring_case(connection: AsyncConnection) -> None:
    await _user(connection, "Admin@Example.com")

    with pytest.raises(IntegrityError, match="users_email_key"):
        await _user(connection, "admin@example.com")


async def test_sessions_are_deleted_with_their_user(connection: AsyncConnection) -> None:
    user_id = await _user(connection)
    await _session(connection, user_id=user_id)

    await connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    assert await connection.scalar(text("SELECT count(*) FROM sessions")) == 0


async def test_session_token_hash_must_be_a_sha256_digest(connection: AsyncConnection) -> None:
    user_id = await _user(connection)

    with pytest.raises(IntegrityError, match="ck_sessions_token_hash_sha256"):
        await _session(connection, user_id=user_id, token_hash=b"short")


async def test_new_project_defaults(connection: AsyncConnection) -> None:
    project_id = await _project(connection)

    row = (
        await connection.execute(
            text(
                "SELECT content_capture_enabled, retention_days, deleted_at, "
                "created_at IS NOT NULL AND updated_at IS NOT NULL AS stamped "
                "FROM projects WHERE id = :id"
            ),
            {"id": project_id},
        )
    ).one()

    assert tuple(row) == (False, None, None, True)


@pytest.mark.parametrize("slug", ["-starts-with-dash", "Upper", "has space", "under_score", ""])
async def test_project_slug_must_match_the_pattern(connection: AsyncConnection, slug: str) -> None:
    with pytest.raises(IntegrityError, match="ck_projects_slug_format"):
        await _project(connection, slug=slug)


async def test_project_name_cannot_be_empty(connection: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_projects_name_length"):
        await _project(connection, name="")


@pytest.mark.parametrize("retention_days", [-1, 3651])
async def test_project_retention_days_out_of_range_is_rejected(
    connection: AsyncConnection, retention_days: int
) -> None:
    with pytest.raises(IntegrityError, match="ck_projects_retention_days_range"):
        await _project(connection, retention_days=retention_days)


@pytest.mark.parametrize("retention_days", [0, 1, 3650])
async def test_project_retention_days_in_range_is_accepted(
    connection: AsyncConnection, retention_days: int
) -> None:
    await _project(connection, retention_days=retention_days)


async def test_project_slug_is_unique_among_live_projects(connection: AsyncConnection) -> None:
    await _project(connection)

    with pytest.raises(IntegrityError, match="uq_projects_workspace_slug_live"):
        await _project(connection)


async def test_project_slug_can_be_reused_after_soft_delete(
    connection: AsyncConnection,
) -> None:
    await _project(connection, deleted_at=NOW)

    await _project(connection)


async def test_api_key_prefix_is_unique(connection: AsyncConnection) -> None:
    project_id = await _project(connection)
    await _api_key(connection, project_id=project_id)

    with pytest.raises(IntegrityError, match="api_keys_prefix_key"):
        await _api_key(connection, project_id=project_id)


@pytest.mark.parametrize("prefix", ["a1B2c3D", "a1B2c3D!", "a1B2_3D4"])
async def test_api_key_prefix_must_be_eight_base62_characters(
    connection: AsyncConnection, prefix: str
) -> None:
    with pytest.raises(IntegrityError, match="ck_api_keys_prefix_format"):
        await _api_key(connection, prefix=prefix)


async def test_api_key_secret_hash_must_be_a_sha256_digest(connection: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_api_keys_secret_hash_sha256"):
        await _api_key(connection, secret_hash=b"x" * 31)


async def test_api_key_requires_an_existing_project(connection: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="api_keys_project_id_fkey"):
        await _api_key(connection, project_id=uuid.uuid4())
