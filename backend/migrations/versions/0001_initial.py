"""Initial schema: extensions, every table, constraints, indexes and the default workspace.

Revision ID: 0001
Revises:
Created: 2026-12-20

The tables, columns and indexes follow docs/DATA_MODEL.md. Constraint names are stable: tests
and error handling refer to them.
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Fixed so that every installation has the same default workspace (ADR 0007).
DEFAULT_WORKSPACE_ID = "00000000-0000-7000-8000-000000000001"

NOW = sa.text("now()")
SHA256_BYTES = 32


def _id() -> sa.Column[Any]:
    return sa.Column("id", sa.Uuid(), primary_key=True)


def _timestamp(name: str, *, nullable: bool = False, now: bool = True) -> sa.Column[Any]:
    """A ``timestamptz`` column. Required ones default to ``now()`` unless ``now=False``."""
    default = NOW if now and not nullable else None
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, server_default=default)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    _create_access_tables()
    _create_tenancy_tables()


def _create_access_tables() -> None:
    op.create_table(
        "users",
        _id(),
        sa.Column("email", postgresql.CITEXT(), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
        _timestamp("password_changed_at"),
        _timestamp("last_login_at", nullable=True),
        _timestamp("created_at"),
    )
    op.create_table(
        "sessions",
        _id(),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("token_hash", postgresql.BYTEA(), nullable=False, unique=True),
        _timestamp("created_at"),
        _timestamp("last_seen_at"),
        _timestamp("expires_at", now=False),
        _timestamp("revoked_at", nullable=True),
        sa.CheckConstraint(
            f"octet_length(token_hash) = {SHA256_BYTES}", name="ck_sessions_token_hash_sha256"
        ),
    )


def _create_tenancy_tables() -> None:
    workspaces = op.create_table(
        "workspaces",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        _timestamp("created_at"),
    )
    op.bulk_insert(workspaces, [{"id": DEFAULT_WORKSPACE_ID, "name": "Default"}])

    op.create_table(
        "projects",
        _id(),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column(
            "content_capture_enabled", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("retention_days", sa.Integer(), nullable=True),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        _timestamp("deleted_at", nullable=True),
        sa.CheckConstraint("char_length(name) >= 1", name="ck_projects_name_length"),
        sa.CheckConstraint("slug ~ '^[a-z0-9][a-z0-9-]{0,63}$'", name="ck_projects_slug_format"),
        sa.CheckConstraint(
            "retention_days IS NULL OR retention_days BETWEEN 0 AND 3650",
            name="ck_projects_retention_days_range",
        ),
    )
    op.create_index(
        "uq_projects_workspace_slug_live",
        "projects",
        ["workspace_id", "slug"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "api_keys",
        _id(),
        sa.Column(
            "project_id", sa.Uuid(), sa.ForeignKey("projects.id"), nullable=False, index=True
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("prefix", sa.CHAR(8), nullable=False, unique=True),
        sa.Column("secret_hash", postgresql.BYTEA(), nullable=False),
        _timestamp("created_at"),
        _timestamp("last_used_at", nullable=True),
        _timestamp("revoked_at", nullable=True),
        sa.CheckConstraint("prefix ~ '^[A-Za-z0-9]{8}$'", name="ck_api_keys_prefix_format"),
        sa.CheckConstraint(
            f"octet_length(secret_hash) = {SHA256_BYTES}", name="ck_api_keys_secret_hash_sha256"
        ),
    )


def downgrade() -> None:
    raise NotImplementedError("Qorvexa migrations are forward-only (DATA_MODEL §8).")
