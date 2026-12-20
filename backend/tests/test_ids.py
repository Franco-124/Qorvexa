import uuid

from app.core.ids import uuid7


def test_uuid7_sets_version_and_variant() -> None:
    value = uuid7()

    assert value.version == 7
    assert value.variant == uuid.RFC_4122


def test_uuid7_starts_with_the_millisecond_timestamp() -> None:
    value = uuid7(now_ms=1_766_232_000_123)

    assert value.int >> 80 == 1_766_232_000_123


def test_uuid7_orders_by_time() -> None:
    earlier = uuid7(now_ms=1_000)
    later = uuid7(now_ms=1_001)

    assert earlier < later


def test_uuid7_values_are_unique() -> None:
    assert len({uuid7(now_ms=1_000) for _ in range(1_000)}) == 1_000
