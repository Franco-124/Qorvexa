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

MONEY = sa.Numeric(20, 10)
PRICE = sa.Numeric(18, 9)
SPAN_KINDS = ("trace", "agent", "workflow", "llm", "tool", "retrieval", "custom")
COST_SOURCES = ("provider_reported", "calculated", "estimated", "unavailable")
COST_REASONS = ("unknown_model", "missing_usage", "missing_price_dimension")
TOKEN_COLUMNS = (
    "input_tokens",
    "output_tokens",
    "cached_input_tokens",
    "cache_write_input_tokens",
    "reasoning_tokens",
)
# Usage and cost exist only on llm spans (ADR 0005: no double counting).
LLM_ONLY_COLUMNS = (
    *TOKEN_COLUMNS,
    "usage_details",
    "cost_amount",
    "cost_currency",
    "cost_source",
    "cost_reason",
    "cost_method",
    "pricing_record_id",
)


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
    _create_pricing_tables()
    _create_traces()
    _create_spans()
    _create_span_events()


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


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _hex(column: str, length: int) -> str:
    return f"{column} ~ '^[0-9a-f]{{{length}}}$'"


def _create_pricing_tables() -> None:
    op.create_table(
        "pricing_catalog_versions",
        sa.Column("version", sa.String(32), primary_key=True),
        sa.Column("source", sa.String(256), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False),
        _timestamp("loaded_at"),
        sa.CheckConstraint("record_count >= 0", name="ck_pricing_catalog_versions_count"),
    )
    op.create_table(
        "pricing_records",
        _id(),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column(
            "aliases", postgresql.ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'")
        ),
        sa.Column("input_per_mtok", PRICE, nullable=False),
        sa.Column("output_per_mtok", PRICE, nullable=False),
        sa.Column("cached_input_per_mtok", PRICE, nullable=True),
        sa.Column("cache_write_per_mtok", PRICE, nullable=True),
        sa.Column("currency", sa.CHAR(3), nullable=False, server_default="USD"),
        _timestamp("effective_from", now=False),
        _timestamp("effective_to", nullable=True),
        sa.Column("source", sa.String(256), nullable=False),
        sa.Column(
            "catalog_version",
            sa.String(32),
            sa.ForeignKey("pricing_catalog_versions.version"),
            nullable=True,
        ),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        _timestamp("created_at"),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="ck_pricing_records_effective_range",
        ),
        sa.CheckConstraint(
            "input_per_mtok >= 0 AND output_per_mtok >= 0 "
            "AND coalesce(cached_input_per_mtok, 0) >= 0 "
            "AND coalesce(cache_write_per_mtok, 0) >= 0",
            name="ck_pricing_records_prices_non_negative",
        ),
        postgresql.ExcludeConstraint(
            ("provider", "="),
            ("model", "="),
            (sa.text("tstzrange(effective_from, effective_to)"), "&&"),
            using="gist",
            name="ex_pricing_records_no_overlap",
        ),
    )
    op.create_index(
        "ix_pricing_records_lookup",
        "pricing_records",
        ["provider", "model", sa.text("effective_from DESC")],
    )
    op.create_index(
        "ix_pricing_records_aliases", "pricing_records", ["aliases"], postgresql_using="gin"
    )


def _create_traces() -> None:
    zero = sa.text("0")
    counters = [
        sa.Column(name, sa.Integer(), nullable=False, server_default=zero)
        for name in ("span_count", "llm_call_count", "error_count", "usage_unknown_count")
    ]
    token_sums = [
        sa.Column(name, sa.BigInteger(), nullable=False, server_default=zero)
        for name in ("input_tokens", "output_tokens", "cached_input_tokens", "reasoning_tokens")
    ]
    cost_flags = [
        sa.Column(name, sa.Integer(), nullable=False, server_default=zero)
        for name in ("cost_unavailable_count", "cost_estimated_count")
    ]
    op.create_table(
        "traces",
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id"), primary_key=True),
        sa.Column("trace_id", sa.CHAR(32), primary_key=True),
        sa.Column("root_span_id", sa.CHAR(16), nullable=True),
        sa.Column("name", sa.String(256), nullable=True),
        sa.Column("agent_name", sa.String(128), nullable=True),
        sa.Column("workflow_name", sa.String(128), nullable=True),
        sa.Column("environment", sa.String(64), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        _timestamp("start_time", now=False),
        _timestamp("end_time", now=False),
        sa.Column("duration_ms", sa.Double(), nullable=False),
        *counters,
        *token_sums,
        sa.Column("cost_amount", MONEY, nullable=False, server_default=zero),
        sa.Column("cost_currency", sa.CHAR(3), nullable=False, server_default="USD"),
        *cost_flags,
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.CheckConstraint(_hex("trace_id", 32), name="ck_traces_trace_id_format"),
        sa.CheckConstraint(
            _in("status", ("success", "error", "incomplete")), name="ck_traces_status"
        ),
    )
    indexes: dict[str, list[str | sa.TextClause]] = {
        "ix_traces_start": ["project_id", sa.text("start_time DESC"), "trace_id"],
        "ix_traces_status": ["project_id", "status", sa.text("start_time DESC")],
        "ix_traces_agent": ["project_id", "agent_name", sa.text("start_time DESC")],
        "ix_traces_workflow": ["project_id", "workflow_name", sa.text("start_time DESC")],
    }
    for name, columns in indexes.items():
        op.create_index(name, "traces", columns)


def _span_columns() -> list[sa.Column[Any]]:
    return [
        sa.Column("project_id", sa.Uuid(), primary_key=True),
        sa.Column("span_id", sa.CHAR(16), primary_key=True),
        sa.Column("trace_id", sa.CHAR(32), nullable=False),
        # No foreign key: children can arrive before their parent.
        sa.Column("parent_span_id", sa.CHAR(16), nullable=True),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("agent_name", sa.String(128), nullable=True),
        sa.Column("workflow_name", sa.String(128), nullable=True),
        sa.Column("environment", sa.String(64), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error_type", sa.String(128), nullable=True),
        sa.Column("error_message", sa.String(2048), nullable=True),
        _timestamp("start_time", now=False),
        _timestamp("end_time", now=False),
        sa.Column("duration_ms", sa.Double(), nullable=False),
        sa.Column("provider", sa.String(64), nullable=True),
        sa.Column("model", sa.String(128), nullable=True),
        *(sa.Column(name, sa.BigInteger(), nullable=True) for name in TOKEN_COLUMNS),
        sa.Column("usage_details", postgresql.JSONB(), nullable=True),
        sa.Column("cost_amount", MONEY, nullable=True),
        sa.Column("cost_currency", sa.CHAR(3), nullable=True),
        sa.Column("cost_source", sa.String(20), nullable=True),
        sa.Column("cost_reason", sa.String(32), nullable=True),
        sa.Column("cost_method", sa.String(16), nullable=True),
        sa.Column(
            "pricing_record_id", sa.Uuid(), sa.ForeignKey("pricing_records.id"), nullable=True
        ),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("content", postgresql.JSONB(), nullable=True),
        sa.Column("sdk_name", sa.String(32), nullable=False),
        sa.Column("sdk_version", sa.String(32), nullable=False),
        _timestamp("ingested_at"),
    ]


def _span_constraints() -> list[sa.Constraint]:
    def check(condition: str, name: str) -> sa.CheckConstraint:
        return sa.CheckConstraint(condition, name=f"ck_spans_{name}")

    llm_only_null = " AND ".join(f"{column} IS NULL" for column in LLM_ONLY_COLUMNS)
    tokens_non_negative = " AND ".join(f"coalesce({c}, 0) >= 0" for c in TOKEN_COLUMNS)
    return [
        sa.ForeignKeyConstraint(
            ["project_id", "trace_id"],
            ["traces.project_id", "traces.trace_id"],
            name="fk_spans_trace",
        ),
        sa.UniqueConstraint("project_id", "event_id", name="uq_spans_project_event"),
        check(_hex("span_id", 16), "span_id_format"),
        check(_hex("trace_id", 32), "trace_id_format"),
        check("parent_span_id IS NULL OR parent_span_id <> span_id", "parent_differs"),
        check(_in("kind", SPAN_KINDS), "kind"),
        check(_in("status", ("success", "error")), "status"),
        check("end_time >= start_time", "time_order"),
        check("duration_ms >= 0", "duration_non_negative"),
        check(f"kind = 'llm' OR ({llm_only_null})", "usage_only_on_llm"),
        check(
            "kind <> 'llm' OR (provider IS NOT NULL AND model IS NOT NULL "
            "AND cost_source IS NOT NULL)",
            "llm_required_fields",
        ),
        check(tokens_non_negative, "tokens_non_negative"),
        check(
            "input_tokens IS NULL OR "
            "coalesce(cached_input_tokens, 0) + coalesce(cache_write_input_tokens, 0) "
            "<= input_tokens",
            "input_token_subsets",
        ),
        check(
            "output_tokens IS NULL OR coalesce(reasoning_tokens, 0) <= output_tokens",
            "reasoning_within_output",
        ),
        check(f"cost_source IS NULL OR {_in('cost_source', COST_SOURCES)}", "cost_source"),
        check(
            "cost_source IS NULL OR ((cost_amount IS NULL) = (cost_source = 'unavailable'))",
            "cost_amount_matches_source",
        ),
        check("cost_amount IS NULL OR cost_amount >= 0", "cost_non_negative"),
        check("(cost_amount IS NULL) = (cost_currency IS NULL)", "cost_currency"),
        check(
            f"cost_reason IS NULL OR ({_in('cost_reason', COST_REASONS)} "
            "AND cost_source IN ('estimated', 'unavailable'))",
            "cost_reason",
        ),
    ]


def _create_spans() -> None:
    op.create_table("spans", *_span_columns(), *_span_constraints())
    llm = sa.text("kind = 'llm'")
    op.create_index("ix_spans_trace", "spans", ["project_id", "trace_id"])
    op.create_index(
        "ix_spans_llm_start", "spans", ["project_id", "start_time"], postgresql_where=llm
    )
    op.create_index(
        "ix_spans_llm_model",
        "spans",
        ["project_id", "model", "start_time"],
        postgresql_where=llm,
    )
    op.create_index("ix_spans_agent", "spans", ["project_id", "agent_name", "start_time"])
    op.create_index("ix_spans_workflow", "spans", ["project_id", "workflow_name", "start_time"])
    op.create_index(
        "ix_spans_metadata",
        "spans",
        ["metadata"],
        postgresql_using="gin",
        postgresql_ops={"metadata": "jsonb_path_ops"},
    )


def _create_span_events() -> None:
    op.create_table(
        "span_events",
        sa.Column("project_id", sa.Uuid(), primary_key=True),
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("trace_id", sa.CHAR(32), nullable=False),
        # No foreign key: the span may arrive later.
        sa.Column("span_id", sa.CHAR(16), nullable=True),
        sa.Column("name", sa.String(256), nullable=False),
        _timestamp("timestamp", now=False),
        sa.Column("attributes", postgresql.JSONB(), nullable=False, server_default="{}"),
        _timestamp("ingested_at"),
        sa.ForeignKeyConstraint(
            ["project_id", "trace_id"],
            ["traces.project_id", "traces.trace_id"],
            name="fk_span_events_trace",
        ),
        sa.CheckConstraint(_hex("trace_id", 32), name="ck_span_events_trace_id_format"),
        sa.CheckConstraint(
            f"span_id IS NULL OR {_hex('span_id', 16)}", name="ck_span_events_span_id_format"
        ),
    )
    op.create_index("ix_span_events_trace", "span_events", ["project_id", "trace_id"])


def downgrade() -> None:
    raise NotImplementedError("Qorvexa migrations are forward-only (DATA_MODEL §8).")
