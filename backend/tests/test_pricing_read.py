"""Reading the pricing registry (API_CONTRACTS §9, ADR 0004): prices by name, alias and date."""

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.core.database import create_engine, create_session_factory, transaction
from app.pricing.engine import select_price
from app.pricing.service import load_prices
from app.pricing.types import PriceRecord
from tests.admin import admin_client, create_admin, log_in, run_sql

PRICING = "/api/v1/pricing"
JAN = datetime(2026, 1, 1, tzinfo=UTC)
JUN = datetime(2026, 6, 1, tzinfo=UTC)
MAR = "2026-03-01T00:00:00Z"


@pytest.fixture
def client(migrated_database_url: str) -> Iterator[TestClient]:
    with admin_client(migrated_database_url) as test_client:
        log_in(test_client, create_admin(migrated_database_url))
        yield test_client


@pytest.fixture
def provider() -> str:
    """A provider of its own per test: tests share one database and commit their rows."""
    return f"p-{uuid.uuid4().hex[:8]}"


def _insert(
    url: str,
    provider: str,
    model: str = "m1",
    aliases: tuple[str, ...] = (),
    start: datetime = JAN,
    end: datetime | None = None,
    price: str = "0.40",
) -> str:
    record_id = uuid.uuid4()
    run_sql(
        url,
        "INSERT INTO pricing_records (id, provider, model, aliases, input_per_mtok, "
        "output_per_mtok, cached_input_per_mtok, effective_from, effective_to, source) "
        "VALUES (:id, :provider, :model, :aliases, :price, 1.6, 0, :start, :end, 'test')",
        id=record_id,
        provider=provider,
        model=model,
        aliases=list(aliases),
        price=Decimal(price),
        start=start,
        end=end,
    )
    return str(record_id)


def _ids(client: TestClient, provider: str, **params: str) -> list[object]:
    response = client.get(PRICING, params={"provider": provider, **params})
    assert response.status_code == 200, response.text
    return [price["id"] for price in response.json()["data"]]


def test_price_has_the_contract_shape(
    client: TestClient, provider: str, migrated_database_url: str
) -> None:
    record_id = _insert(migrated_database_url, provider, aliases=("m1-b", "m1-a"))

    price = client.get(f"{PRICING}/{provider}/m1").json()

    assert price == {
        "id": record_id,
        "provider": provider,
        "model": "m1",
        "aliases": ["m1-a", "m1-b"],
        "prices_per_million": {
            "input": "0.400000000",
            "cached_input": "0.000000000",
            "cache_write": None,
            "output": "1.600000000",
        },
        "long_context": None,
        "currency": "USD",
        "effective_from": "2026-01-01T00:00:00.000000Z",
        "effective_to": None,
        "source": "test",
        "origin": "admin",
    }
    assert client.get(PRICING, params={"provider": provider}).json() == {"data": [price]}


def test_list_by_date_and_history(
    client: TestClient, provider: str, migrated_database_url: str
) -> None:
    old = _insert(migrated_database_url, provider, end=JUN)
    new = _insert(migrated_database_url, provider, start=JUN)

    assert _ids(client, provider) == [new]
    assert _ids(client, provider, at=MAR) == [old]
    assert _ids(client, provider, include_history="true", at=MAR) == [new, old]


def test_get_price_matches_aliases_dates_and_slashes(
    client: TestClient, provider: str, migrated_database_url: str
) -> None:
    price = _insert(migrated_database_url, provider, model="org/m1", aliases=("m1-2026",))

    assert client.get(f"{PRICING}/{provider}/org/m1").json()["id"] == price
    assert client.get(f"{PRICING}/{provider}/m1-2026").json()["id"] == price
    assert _ids(client, provider, model="m1-2026") == [price]
    before = client.get(f"{PRICING}/{provider}/org/m1", params={"at": "2025-01-01T00:00:00Z"})
    assert before.status_code == 404
    assert client.get(f"{PRICING}/{provider}/m").status_code == 404


@pytest.mark.parametrize("path", ["", "/openai/m"])
def test_reading_prices_needs_an_admin(migrated_database_url: str, path: str) -> None:
    with admin_client(migrated_database_url) as anonymous:
        assert anonymous.get(f"{PRICING}{path}").status_code == 401


def test_catalog_prices_say_so(
    client: TestClient, provider: str, migrated_database_url: str
) -> None:
    _insert(migrated_database_url, provider)
    run_sql(
        migrated_database_url,
        "WITH v AS (INSERT INTO pricing_catalog_versions (version, source, record_count) "
        "VALUES (:p, 'catalog', 1) RETURNING version) "
        "UPDATE pricing_records SET catalog_version = (SELECT version FROM v) WHERE provider = :p",
        p=provider,
    )

    assert client.get(f"{PRICING}/{provider}/m1").json()["origin"] == "catalog"


def test_load_prices_feeds_the_cost_engine(provider: str, migrated_database_url: str) -> None:
    _insert(migrated_database_url, provider, aliases=("m1-old",), end=JUN)
    _insert(migrated_database_url, provider, start=JUN, price="9")
    _insert(migrated_database_url, provider, model="unrelated")

    async def load() -> list[PriceRecord]:
        engine = create_engine(Settings(database_url=SecretStr(migrated_database_url)))
        try:
            async with transaction(create_session_factory(engine)) as session:
                assert await load_prices(session, set()) == []
                return await load_prices(session, {(provider, "m1"), (provider, "m1-old")})
        finally:
            await engine.dispose()

    records = asyncio.run(load())

    assert [record.model for record in records] == ["m1", "m1"]
    price = select_price(records, provider, "m1-old", datetime(2026, 3, 1, tzinfo=UTC))
    assert price is not None
    assert price.input_per_mtok == Decimal("0.4")
