"""HTTP delivery of one batch to the ingestion API (API_CONTRACTS §6)."""

import json
import logging
from types import SimpleNamespace

import httpx
import pytest

from qorvexa import sender as sender_module
from qorvexa.records import SDK_VERSION, Record
from qorvexa.sender import Delivery, HttpSender

API_KEY = "qvx_abc123_secretvalue"
RECORDS: list[Record] = [{"event_type": "event", "event_id": "e1"}]


def _sender(handler: object, *, endpoint: str = "http://qorvexa:8000") -> HttpSender:
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    return HttpSender(endpoint=endpoint, api_key=API_KEY, timeout=1.0, transport=transport)


def _reply(status: int, body: object = None, headers: dict[str, str] | None = None) -> object:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body, headers=headers)

    return handler


def test_posts_the_batch_envelope_with_bearer_key() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(202, json={"accepted": 1, "duplicates": 0, "rejected": []})

    assert _sender(handler).send(RECORDS).delivery is Delivery.SENT

    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == "http://qorvexa:8000/api/v1/events/batch"
    assert request.headers["authorization"] == f"Bearer {API_KEY}"
    assert request.headers["content-type"] == "application/json"
    assert request.headers["user-agent"] == f"qorvexa-python/{SDK_VERSION}"
    body = json.loads(request.content)
    assert body["schema_version"] == 1
    assert body["records"] == RECORDS


def test_endpoint_with_path_prefix_is_kept() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(202, json={"accepted": 1, "duplicates": 0, "rejected": []})

    _sender(handler, endpoint="https://example.test/qorvexa").send(RECORDS)

    assert seen == ["https://example.test/qorvexa/api/v1/events/batch"]


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_rate_limit_and_server_errors_are_retryable(status: int) -> None:
    assert _sender(_reply(status)).send(RECORDS).delivery is Delivery.RETRY


@pytest.mark.parametrize(
    "error",
    [httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), httpx.RemoteProtocolError("x")],
)
def test_network_errors_are_retryable_and_not_raised(error: Exception) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    assert _sender(handler).send(RECORDS).delivery is Delivery.RETRY


@pytest.mark.parametrize("status", [400, 401, 403, 413, 415, 422])
def test_client_errors_drop_the_batch(status: int, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        result = _sender(_reply(status, {"detail": "nope"})).send(RECORDS)

    assert result.delivery is Delivery.DROPPED
    assert str(status) in caplog.text
    assert API_KEY not in caplog.text


def test_unauthorized_is_logged_as_error(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        _sender(_reply(401)).send(RECORDS)

    assert [r.levelno for r in caplog.records] == [logging.ERROR]


def test_unauthorized_is_logged_at_most_once_per_minute(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [1000.0]
    monkeypatch.setattr(sender_module, "time", SimpleNamespace(monotonic=lambda: now[0]))
    sender = _sender(_reply(401))

    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        for elapsed in (0.0, 1.0, 59.0, 61.0):
            now[0] = 1000.0 + elapsed
            assert sender.send(RECORDS).delivery is Delivery.DROPPED

    assert len([r for r in caplog.records if "401" in r.getMessage()]) == 2


@pytest.mark.parametrize("status", [429, 503])
def test_retry_after_seconds_are_reported(status: int) -> None:
    result = _sender(_reply(status, headers={"Retry-After": "7"})).send(RECORDS)

    assert result.delivery is Delivery.RETRY
    assert result.retry_after == 7.0


@pytest.mark.parametrize("value", ["", "soon", "-3", "nan", "inf", "Wed, 21 Oct 2015 07:28:00 GMT"])
def test_invalid_retry_after_is_ignored(value: str) -> None:
    result = _sender(_reply(429, headers={"Retry-After": value})).send(RECORDS)

    assert result.delivery is Delivery.RETRY
    assert result.retry_after is None


def test_dropped_batch_counts_every_record_as_rejected() -> None:
    records: list[Record] = [{"event_id": "e1"}, {"event_id": "e2"}]

    result = _sender(_reply(422)).send(records)

    assert (result.delivery, result.rejected) == (Delivery.DROPPED, 2)


def test_sent_batch_counts_per_record_rejections() -> None:
    body = {"accepted": 1, "duplicates": 0, "rejected": [{"index": 1, "code": "too_large"}]}

    result = _sender(_reply(202, body)).send(RECORDS)

    assert (result.delivery, result.rejected) == (Delivery.SENT, 1)


def test_rejected_records_are_logged_without_server_messages(
    caplog: pytest.LogCaptureFixture,
) -> None:
    result = {
        "accepted": 0,
        "duplicates": 0,
        "rejected": [{"index": 0, "event_id": "e1", "code": "validation_error", "message": "x"}],
    }

    with caplog.at_level(logging.WARNING, logger="qorvexa"):
        assert _sender(_reply(202, result)).send(RECORDS).delivery is Delivery.SENT

    assert "1 record" in caplog.text
    assert "validation_error" in caplog.text
    assert "message" not in caplog.text


def test_unexpected_response_body_still_counts_as_sent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(202, content=b"not json")

    assert _sender(handler).send(RECORDS).delivery is Delivery.SENT


def test_unserializable_records_are_dropped_not_raised() -> None:
    sender = _sender(_reply(202))

    assert sender.send([{"bad": object()}]).delivery is Delivery.DROPPED


def test_close_is_idempotent() -> None:
    sender = _sender(_reply(202))

    sender.close()
    sender.close()
