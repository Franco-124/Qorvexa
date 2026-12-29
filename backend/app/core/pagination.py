"""Opaque keyset cursors (API_CONTRACTS §1.3)."""

import base64
import json
from dataclasses import dataclass
from typing import Annotated

from fastapi import Query

from app.core.errors import ApiError, ErrorCode

_MAX_CURSOR_LENGTH = 512

PageLimit = Annotated[int, Query(ge=1, le=200)]
DEFAULT_PAGE_LIMIT = 50


@dataclass(frozen=True, slots=True)
class Cursor:
    """The last row of a page: its sort order, sort value and ID."""

    sort: str
    value: str
    id: str


def invalid_cursor() -> ApiError:
    return ApiError(ErrorCode.BAD_REQUEST, "Invalid cursor.")


def encode_cursor(cursor: Cursor) -> str:
    text = json.dumps({"s": cursor.sort, "v": cursor.value, "i": cursor.id})
    return base64.urlsafe_b64encode(text.encode()).decode()


def decode_cursor(text: str, sort: str) -> Cursor:
    """Read a cursor of a list sorted by ``sort``, or raise ``400``.

    ``value`` and ``id`` come from the client: check their format before using them.
    """
    if len(text) > _MAX_CURSOR_LENGTH:
        raise invalid_cursor()
    try:
        fields = json.loads(base64.b64decode(text, altchars=b"-_", validate=True))
        cursor = Cursor(sort=fields["s"], value=fields["v"], id=fields["i"])
    except (ValueError, KeyError, TypeError):
        raise invalid_cursor() from None
    if cursor.sort != sort or not isinstance(cursor.value, str) or not isinstance(cursor.id, str):
        raise invalid_cursor()
    return cursor
