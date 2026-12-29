"""The timestamp format of the API (API_CONTRACTS §1.4)."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import PlainSerializer


def format_utc(value: datetime) -> str:
    """RFC 3339 in UTC with ``Z``, always with six fractional digits."""
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


UtcTimestamp = Annotated[datetime, PlainSerializer(format_utc, return_type=str)]
