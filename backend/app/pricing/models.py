"""ORM models of the pricing registry. Used only by ``app.pricing.repository``."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CatalogVersionRow(Base):
    """``loaded_at`` is left to its database default."""

    __tablename__ = "pricing_catalog_versions"

    version: Mapped[str] = mapped_column(primary_key=True)
    source: Mapped[str]
    record_count: Mapped[int]


class PricingRow(Base):
    __tablename__ = "pricing_records"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    provider: Mapped[str]
    model: Mapped[str]
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text))
    input_per_mtok: Mapped[Decimal]
    output_per_mtok: Mapped[Decimal]
    cached_input_per_mtok: Mapped[Decimal | None]
    cache_write_per_mtok: Mapped[Decimal | None]
    long_context_above_tokens: Mapped[int | None]
    long_input_per_mtok: Mapped[Decimal | None]
    long_output_per_mtok: Mapped[Decimal | None]
    long_cached_input_per_mtok: Mapped[Decimal | None]
    long_cache_write_per_mtok: Mapped[Decimal | None]
    currency: Mapped[str]
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str]
    catalog_version: Mapped[str | None]
    created_by: Mapped[uuid.UUID | None]
