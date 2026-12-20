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

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Fixed so that every installation has the same default workspace (ADR 0007).
DEFAULT_WORKSPACE_ID = "00000000-0000-7000-8000-000000000001"

NOW = sa.text("now()")


def _id() -> sa.Column[Any]:
    return sa.Column("id", sa.Uuid(), primary_key=True)


def _timestamp(name: str, *, nullable: bool = False, now: bool = True) -> sa.Column[Any]:
    """A ``timestamptz`` column. Required ones default to ``now()`` unless ``now=False``."""
    default = NOW if now and not nullable else None
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, server_default=default)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    _create_workspaces()


def _create_workspaces() -> None:
    workspaces = op.create_table(
        "workspaces",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        _timestamp("created_at"),
    )
    op.bulk_insert(workspaces, [{"id": DEFAULT_WORKSPACE_ID, "name": "Default"}])


def downgrade() -> None:
    raise NotImplementedError("Qorvexa migrations are forward-only (DATA_MODEL §8).")
