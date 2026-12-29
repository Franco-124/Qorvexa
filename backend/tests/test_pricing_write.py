"""Adding prices (API_CONTRACTS §9, ADR 0004): the registry is append-only."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tests.admin import admin_client, create_admin, log_in

PRICING = "/api/v1/pricing"
JAN, MAR, JUN = ("2026-01-01T00:00:00Z", "2026-03-01T00:00:00Z", "2026-06-01T00:00:00Z")
JUN_OUT = "2026-06-01T00:00:00.000000Z"


@pytest.fixture
def client(migrated_database_url: str) -> Iterator[TestClient]:
    with admin_client(migrated_database_url) as test_client:
        log_in(test_client, create_admin(migrated_database_url))
        yield test_client


@pytest.fixture
def provider() -> str:
    """A provider of its own per test: tests share one database and commit their rows."""
    return f"p-{uuid.uuid4().hex[:8]}"


def _body(provider: str, /, **changes: object) -> dict[str, object]:
    return {
        "provider": provider,
        "model": "m1",
        "prices_per_million": {"input": "0.40", "output": "1.60"},
        "effective_from": JAN,
        "source": "https://example.com/pricing",
        **changes,
    }


def _add(client: TestClient, provider: str, **changes: object) -> dict[str, object]:
    response = client.post(PRICING, json=_body(provider, **changes))
    assert response.status_code == 201, response.text
    return dict(response.json())


def _list(client: TestClient, provider: str, **params: str) -> list[dict[str, object]]:
    response = client.get(PRICING, params={"provider": provider, **params})
    assert response.status_code == 200, response.text
    return list(response.json()["data"])


def test_added_price_has_the_contract_shape(client: TestClient, provider: str) -> None:
    prices = {"input": 0.4, "cached_input": "0", "output": "1.6"}

    price = _add(client, provider, aliases=["m1-b", "m1-a"], prices_per_million=prices)

    assert uuid.UUID(str(price["id"])).version == 7
    assert price == {
        "id": price["id"],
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
        "source": "https://example.com/pricing",
        "origin": "admin",
    }
    assert client.get(f"{PRICING}/{provider}/m1").json() == price


def test_new_price_closes_the_old_one_and_keeps_it(client: TestClient, provider: str) -> None:
    old = _add(client, provider)
    new = _add(client, provider, effective_from=JUN, prices_per_million={"input": 9, "output": 9})

    assert _list(client, provider) == [new]
    assert _list(client, provider, at=MAR) == [{**old, "effective_to": JUN_OUT}]
    history = _list(client, provider, include_history="true")
    assert history == [new, {**old, "effective_to": JUN_OUT}]


def test_added_price_keeps_its_long_context_tier(client: TestClient, provider: str) -> None:
    prices = {"input": "0.8", "output": "3.2"}
    tier = {"above_input_tokens": 100_000, "prices_per_million": prices}

    price = _add(client, provider, long_context=tier)

    assert price["long_context"] == {
        "above_input_tokens": 100_000,
        "prices_per_million": {
            "input": "0.800000000",
            "cached_input": None,
            "cache_write": None,
            "output": "3.200000000",
        },
    }
    assert client.get(f"{PRICING}/{provider}/m1").json() == price


@pytest.mark.parametrize("start", [JAN, "2025-12-01T00:00:00Z"])
def test_price_must_start_after_the_current_one(
    client: TestClient, provider: str, start: str
) -> None:
    current = _add(client, provider)

    response = client.post(PRICING, json=_body(provider, effective_from=start))

    assert response.status_code == 409
    assert response.json()["error"]["details"][0]["field"] == "effective_from"
    assert _list(client, provider, include_history="true") == [current]


def test_alias_of_another_model_is_rejected(client: TestClient, provider: str) -> None:
    _add(client, provider, aliases=["latest"])

    response = client.post(PRICING, json=_body(provider, model="m2", aliases=["latest"]))

    assert response.status_code == 409
    assert response.json()["error"]["details"][0]["field"] == "aliases"
    _add(client, provider, aliases=["latest"], effective_from=JUN)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"provider": "OpenAI"}, "provider"),
        ({"model": ""}, "model"),
        ({"aliases": ["m1"]}, "aliases"),
        ({"prices_per_million": {"input": "-1", "output": "1"}}, "prices_per_million.input"),
        ({"prices_per_million": {"input": "1"}}, "prices_per_million.output"),
        ({"prices_per_million": {"input": "NaN", "output": "1"}}, "prices_per_million.input"),
        ({"currency": "EUR"}, "currency"),
        ({"effective_from": "2026-01-01T00:00:00"}, "effective_from"),
        ({"source": ""}, "source"),
        ({"long_context": {"above_input_tokens": 0}}, "long_context.above_input_tokens"),
    ],
)
def test_invalid_prices_are_rejected(
    client: TestClient, provider: str, changes: dict[str, object], field: str
) -> None:
    response = client.post(PRICING, json=_body(provider, **changes))

    assert response.status_code == 422, response.text
    assert field in [detail["field"] for detail in response.json()["error"]["details"]]


def test_adding_prices_needs_an_admin(migrated_database_url: str) -> None:
    with admin_client(migrated_database_url) as anonymous:
        assert anonymous.post(PRICING, json=_body("openai")).status_code == 401
