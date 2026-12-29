"""Token bucket per API key (API_CONTRACTS §6)."""

from app.ingestion.rate_limit import TokenBuckets
from tests.ingestion import sender, span


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_a_burst_of_twice_the_rate_then_the_steady_rate() -> None:
    clock = Clock()
    buckets = TokenBuckets(rate=2, clock=clock)

    assert [buckets.take("a") for _ in range(5)] == [None] * 4 + [1]
    clock.now += 0.5
    assert [buckets.take("a"), buckets.take("a")] == [None, 1]
    clock.now += 1000
    assert [buckets.take("a") for _ in range(5)] == [None] * 4 + [1]


def test_keys_do_not_share_their_bucket() -> None:
    buckets = TokenBuckets(rate=1, clock=Clock())

    assert [buckets.take("a") for _ in range(3)] == [None, None, 1]
    assert buckets.take("b") is None


def test_requests_over_the_limit_are_told_when_to_retry(migrated_database_url: str) -> None:
    with (
        sender(migrated_database_url, ingest_rate_per_key=1) as limited,
        sender(migrated_database_url) as other,
    ):
        statuses = [limited.send(span()).status_code for _ in range(3)]
        refused = limited.send(span(), path="/api/v1/events")

        assert statuses == [202, 202, 429]
        assert refused.status_code == 429
        assert refused.json()["error"]["code"] == "rate_limited"
        assert refused.headers["Retry-After"] == "1"
        assert len(limited.rows("span_id")) == 2
        assert other.send(span()).status_code == 202
