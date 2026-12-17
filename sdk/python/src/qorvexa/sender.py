"""HTTP delivery of one batch to ``POST /api/v1/events/batch`` (API_CONTRACTS §6, ADR 0009).

:class:`HttpSender` makes exactly one attempt and classifies the outcome; the transport decides
whether to retry. It never raises: every failure maps to a :class:`SendResult`. Logs carry
status codes and rejection codes only, never the API key, record contents or server messages.
"""

from __future__ import annotations

import enum
import json
import logging
import math
import time
from collections.abc import Sequence
from dataclasses import dataclass

import httpx

from qorvexa.records import SDK_NAME, SDK_VERSION, Record, batch

logger = logging.getLogger("qorvexa")

BATCH_PATH = "/api/v1/events/batch"
_RETRYABLE_STATUSES = frozenset({429})
_AUTH_LOG_INTERVAL = 60.0


class Delivery(enum.Enum):
    """Outcome of one send attempt."""

    SENT = "sent"  # the backend accepted the batch (per-record rejections are only logged)
    RETRY = "retry"  # network error, timeout, 429 or 5xx: the same batch may be sent again
    DROPPED = "dropped"  # the batch can never succeed (4xx, unserializable): do not resend


@dataclass(frozen=True)
class SendResult:
    """What one attempt achieved, for the transport's retry decision and counters."""

    delivery: Delivery
    rejected: int = 0  # records refused as invalid: per-record rejections or a dropped batch
    retry_after: float | None = None  # seconds the backend asked to wait (``Retry-After``)


class HttpSender:
    """Sends batches with one reusable ``httpx.Client``. Not thread-safe; owned by one worker."""

    def __init__(
        self,
        *,
        endpoint: str,
        api_key: str,
        timeout: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._url = endpoint.rstrip("/") + BATCH_PATH
        self._client = httpx.Client(
            timeout=timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": f"{SDK_NAME}/{SDK_VERSION}",
            },
        )
        self._last_auth_log: float | None = None

    def send(self, records: Sequence[Record]) -> SendResult:
        """POST ``records`` as one batch and classify the result."""
        try:
            body = json.dumps(batch(records), separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError):
            logger.error("Qorvexa dropped a batch of %d records: not serializable", len(records))
            return SendResult(Delivery.DROPPED, rejected=len(records))
        try:
            response = self._client.post(self._url, content=body.encode("utf-8"))
        except httpx.HTTPError as error:
            logger.warning("Qorvexa could not reach the backend: %s", type(error).__name__)
            return SendResult(Delivery.RETRY)
        if response.status_code == 401:
            self._log_unauthorized()
            return SendResult(Delivery.DROPPED, rejected=len(records))
        return _classify(response, len(records))

    def close(self) -> None:
        """Release pooled connections. Safe to call more than once."""
        self._client.close()

    def _log_unauthorized(self) -> None:
        """Log a rejected API key at most once per minute; every batch would repeat it."""
        now = time.monotonic()
        last = self._last_auth_log
        if last is not None and now - last < _AUTH_LOG_INTERVAL:
            return
        self._last_auth_log = now
        logger.error("Qorvexa backend answered 401: the API key is invalid or revoked")


def _classify(response: httpx.Response, count: int) -> SendResult:
    status = response.status_code
    if status in _RETRYABLE_STATUSES or status >= 500:
        logger.warning("Qorvexa backend answered %d; batch not stored", status)
        return SendResult(Delivery.RETRY, retry_after=_retry_after(response))
    if status >= 400:
        logger.warning("Qorvexa backend answered %d; dropped a batch of %d records", status, count)
        return SendResult(Delivery.DROPPED, rejected=count)
    return SendResult(Delivery.SENT, rejected=_count_rejections(response))


def _retry_after(response: httpx.Response) -> float | None:
    """``Retry-After`` in seconds (API_CONTRACTS §1); anything else is ignored."""
    try:
        seconds = float(response.headers.get("Retry-After", ""))
    except ValueError:
        return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


def _count_rejections(response: httpx.Response) -> int:
    """Log and count per-record rejections of a stored batch."""
    try:
        rejected = response.json().get("rejected") or []
        codes = sorted({str(item["code"]) for item in rejected})
    except Exception:  # an unexpected body must not turn a stored batch into a failure
        logger.debug("Qorvexa could not parse the ingest result (status %d)", response.status_code)
        return 0
    if rejected:
        logger.warning("Qorvexa backend rejected %d record(s): %s", len(rejected), ", ".join(codes))
    return len(rejected)
