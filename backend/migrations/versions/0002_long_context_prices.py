"""Second price tier for long prompts (ADR 0011).

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE_COLUMNS = (
    "long_input_per_mtok",
    "long_output_per_mtok",
    "long_cached_input_per_mtok",
    "long_cache_write_per_mtok",
)


def upgrade() -> None:
    op.add_column(
        "pricing_records", sa.Column("long_context_above_tokens", sa.BigInteger(), nullable=True)
    )
    for name in PRICE_COLUMNS:
        op.add_column("pricing_records", sa.Column(name, sa.Numeric(18, 9), nullable=True))
    op.create_check_constraint(
        "ck_pricing_records_long_context",
        "pricing_records",
        "num_nonnulls(long_context_above_tokens, long_input_per_mtok, long_output_per_mtok) "
        "IN (0, 3) AND (long_context_above_tokens IS NOT NULL "
        "OR num_nonnulls(long_cached_input_per_mtok, long_cache_write_per_mtok) = 0) "
        "AND coalesce(long_context_above_tokens, 1) > 0 "
        + " ".join(f"AND coalesce({name}, 0) >= 0" for name in PRICE_COLUMNS),
    )


def downgrade() -> None:
    raise NotImplementedError("Qorvexa migrations are forward-only (DATA_MODEL §8).")
