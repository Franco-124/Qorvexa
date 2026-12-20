"""Structured JSON logs on stdout, with the request ID and secret redaction."""

import json
import logging
import re
import sys
from datetime import UTC, datetime

from app.core.config import LogLevel
from app.core.context import current_request_id

_RESERVED_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "color_message",
}
_SECRET_PATTERNS = (
    (re.compile(r"qvx_[A-Za-z0-9_-]+"), "qvx_[REDACTED]"),
    (re.compile(r"(?i)bearer\s+\S+"), "Bearer [REDACTED]"),
)


def redact(text: str) -> str:
    """Remove API keys and bearer credentials from a log string."""
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class JsonFormatter(logging.Formatter):
    """One JSON object per line: time, level, logger, message, request_id and extra fields."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        request_id = current_request_id.get()
        if request_id is not None:
            entry["request_id"] = request_id
        for key, value in vars(record).items():
            if key not in _RESERVED_ATTRIBUTES:
                entry[key] = redact(value) if isinstance(value, str) else value
        if record.exc_info:
            entry["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(entry, default=str)


class _QorvexaHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """Marker type, so reconfiguring replaces only the handler installed here."""


def configure_logging(level: LogLevel) -> None:
    """Route every logger, Uvicorn's included, through one JSON handler on stdout."""
    root = logging.getLogger()
    for handler in [h for h in root.handlers if isinstance(h, _QorvexaHandler)]:
        root.removeHandler(handler)
    handler = _QorvexaHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    # The request middleware logs each request with its ID; Uvicorn's access log would repeat it.
    logging.getLogger("uvicorn.access").disabled = True
