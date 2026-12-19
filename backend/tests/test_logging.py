import json
import logging

from app.core.context import current_request_id
from app.core.logging import JsonFormatter, redact


def _format(message: str, **extra: object) -> dict[str, object]:
    record = logging.makeLogRecord({"name": "qorvexa.test", "levelname": "INFO", "msg": message})
    for key, value in extra.items():
        setattr(record, key, value)
    entry: dict[str, object] = json.loads(JsonFormatter().format(record))
    return entry


def test_entry_is_json_with_request_id_and_extra_fields() -> None:
    token = current_request_id.set("01JF3Q9W8M2V6K4T7R5N0P1XYZ")
    try:
        entry = _format("request", status=200, path="/health")
    finally:
        current_request_id.reset(token)

    assert entry["message"] == "request"
    assert entry["level"] == "INFO"
    assert entry["logger"] == "qorvexa.test"
    assert entry["request_id"] == "01JF3Q9W8M2V6K4T7R5N0P1XYZ"
    assert entry["status"] == 200
    assert entry["path"] == "/health"


def test_entry_omits_request_id_outside_a_request() -> None:
    assert "request_id" not in _format("startup")


def test_api_keys_and_bearer_tokens_are_redacted() -> None:
    entry = _format("got qvx_ab12_SECRETvalue", header="Authorization: Bearer abc.def")

    assert entry["message"] == "got qvx_[REDACTED]"
    assert entry["header"] == "Authorization: Bearer [REDACTED]"


def test_redact_leaves_ordinary_text_alone() -> None:
    assert redact("project created") == "project created"
