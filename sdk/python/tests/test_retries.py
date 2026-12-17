"""Retry policy per status against a fake ingestion server, and ``Client.stats()`` (ADR 0009)."""

from conftest import FakeIngest
from qorvexa import Client, ClientStats


def _client(fake_ingest: FakeIngest, **options: object) -> Client:
    return Client(api_key="qvx_test", endpoint=fake_ingest.url, **options)  # type: ignore[arg-type]


def _emit_one_trace(client: Client) -> None:
    with client.trace("run"):
        pass


def test_server_error_is_retried_until_stored(fake_ingest: FakeIngest) -> None:
    fake_ingest.statuses = [500, 503]
    client = _client(fake_ingest, max_retries=3)

    _emit_one_trace(client)

    assert client.flush(timeout=10) is True
    assert len(fake_ingest.requests) == 3
    assert {r["event_id"] for r in fake_ingest.records()} == {fake_ingest.records()[0]["event_id"]}
    assert client.stats() == ClientStats(queued=1, sent=1)
    client.close()


def test_rate_limit_is_retried_after_retry_after(fake_ingest: FakeIngest) -> None:
    fake_ingest.statuses = [429]
    fake_ingest.retry_after = "0"
    client = _client(fake_ingest, max_retries=1)

    _emit_one_trace(client)

    assert client.flush(timeout=10) is True
    assert len(fake_ingest.requests) == 2
    assert client.stats().sent == 1
    client.close()


def test_batch_is_dropped_and_counted_after_max_retries(fake_ingest: FakeIngest) -> None:
    fake_ingest.status = 503
    client = _client(fake_ingest, max_retries=1)

    _emit_one_trace(client)

    assert client.flush(timeout=10) is True
    assert len(fake_ingest.requests) == 2
    assert client.stats() == ClientStats(queued=1, dropped_after_retries=1)
    client.close()


def test_unauthorized_is_not_retried(fake_ingest: FakeIngest) -> None:
    fake_ingest.status = 401
    client = _client(fake_ingest, max_retries=3)

    _emit_one_trace(client)

    assert client.flush(timeout=10) is True
    assert len(fake_ingest.requests) == 1
    assert client.stats() == ClientStats(queued=1, rejected=1)
    client.close()


def test_timeouts_are_retried_then_dropped(fake_ingest: FakeIngest) -> None:
    fake_ingest.delay = 0.5
    client = _client(fake_ingest, timeout=0.1, max_retries=1)

    _emit_one_trace(client)

    assert client.flush(timeout=10) is True
    assert len(fake_ingest.requests) == 2
    assert client.stats().dropped_after_retries == 1
    client.close()


def test_zero_max_retries_sends_once(fake_ingest: FakeIngest) -> None:
    fake_ingest.status = 500
    client = _client(fake_ingest, max_retries=0)

    _emit_one_trace(client)

    assert client.flush(timeout=10) is True
    assert len(fake_ingest.requests) == 1
    client.close()


def test_disabled_client_reports_zero_stats() -> None:
    assert Client(enabled=False).stats() == ClientStats()
