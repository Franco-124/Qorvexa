"""Time range and filters shared by the traces and analytics endpoints (API_CONTRACTS §1.4)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, Query, Request
from pydantic import AwareDatetime

from app.core.errors import ApiError, ErrorCode, ErrorDetail

DEFAULT_RANGE = timedelta(hours=24)
MAX_RANGE = timedelta(days=90)
MAX_METADATA_FILTERS = 5
_METADATA_PREFIX = "metadata."

# PostgreSQL cannot compare text that contains NUL.
FilterText = Annotated[str, Query(min_length=1, max_length=256, pattern=r"^[^\x00]*$")]


@dataclass(frozen=True, slots=True)
class TimeRange:
    """``start <= t < end``, both in UTC."""

    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class Filters:
    """``None`` means "any". Metadata values are compared as exact strings."""

    provider: str | None
    model: str | None
    agent: str | None
    workflow: str | None
    environment: str | None
    status: str | None
    metadata: Mapping[str, str]


def _invalid(field: str, issue: str) -> ApiError:
    details = [ErrorDetail(field=field, issue=issue)]
    return ApiError(ErrorCode.VALIDATION_ERROR, "Request validation failed.", details)


def _time_range(
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
) -> TimeRange:
    try:
        until = end.astimezone(UTC) if end else datetime.now(UTC)
        since = start.astimezone(UTC) if start else until - DEFAULT_RANGE
    except OverflowError:
        raise _invalid("from", "out of range") from None
    if since >= until:
        raise _invalid("from", "must be before 'to'")
    if until - since > MAX_RANGE:
        raise _invalid("from", f"the range must not exceed {MAX_RANGE.days} days")
    return TimeRange(since, until)


def _metadata_filters(request: Request) -> dict[str, str]:
    pairs = {
        name.removeprefix(_METADATA_PREFIX): value
        for name, value in request.query_params.items()
        if name.startswith(_METADATA_PREFIX)
    }
    if len(pairs) > MAX_METADATA_FILTERS:
        raise _invalid("metadata", f"at most {MAX_METADATA_FILTERS} filters")
    if any(not 1 <= len(key) <= 64 or "\x00" in key + value for key, value in pairs.items()):
        raise _invalid("metadata", "invalid key or value")
    return pairs


def _filters(
    request: Request,
    provider: FilterText | None = None,
    model: FilterText | None = None,
    agent: FilterText | None = None,
    workflow: FilterText | None = None,
    environment: FilterText | None = None,
    status: Literal["success", "error"] | None = None,
) -> Filters:
    return Filters(
        provider=provider,
        model=model,
        agent=agent,
        workflow=workflow,
        environment=environment,
        status=status,
        metadata=_metadata_filters(request),
    )


SelectedRange = Annotated[TimeRange, Depends(_time_range)]
CommonFilters = Annotated[Filters, Depends(_filters)]
