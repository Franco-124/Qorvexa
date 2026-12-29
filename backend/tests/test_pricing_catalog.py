"""The bundled price catalog (DATA_MODEL §5): loaded once at startup, never over admin prices."""

import asyncio
import time
import uuid
from collections import Counter
from collections.abc import Iterator

import pytest
from alembic import command
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.core.database import create_engine, create_session_factory
from app.pricing import catalog
from app.pricing.catalog import Catalog, bundled_catalogs
from tests.admin import admin_client, create_admin, log_in
from tests.db import alembic_config, temporary_database

PRICING = "/api/v1/pricing"
JAN, MAR = "2026-01-01T00:00:00Z", "2026-03-01T00:00:00Z"
MAR_OUT = "2026-03-01T00:00:00.000000Z"


@pytest.fixture
def client(migrated_database_url: str) -> Iterator[TestClient]:
    with admin_client(migrated_database_url) as test_client:
        log_in(test_client, create_admin(migrated_database_url))
        yield test_client


@pytest.fixture
def provider() -> str:
    """A provider of its own per test: tests share one database and commit their rows."""
    return f"p-{uuid.uuid4().hex[:8]}"


def _entry(provider: str, /, **changes: object) -> dict[str, object]:
    return {
        "provider": provider,
        "model": "m1",
        "prices_per_million": {"input": "1", "output": "2"},
        "effective_from": JAN,
        "source": "test",
        **changes,
    }


def _load(url: str, *entries: dict[str, object], version: str | None = None) -> str:
    version = version or f"2020.1.{uuid.uuid4().int % 10_000}"

    async def run() -> None:
        engine = create_engine(Settings(database_url=SecretStr(url)))
        try:
            content = {"version": version, "prices": entries}
            await catalog.load(create_session_factory(engine), Catalog.model_validate(content))
        finally:
            await engine.dispose()

    asyncio.run(run())
    return version


def _history(client: TestClient, provider: str) -> list[tuple[object, ...]]:
    response = client.get(PRICING, params={"provider": provider, "include_history": "true"})
    return [
        (p["model"], p["origin"], p["effective_from"][:7], p["effective_to"])
        for p in response.json()["data"]
    ]


def test_bundled_catalogs_name_each_model_once() -> None:
    for bundled in bundled_catalogs():
        names = Counter(
            (entry.provider, name)
            for entry in bundled.prices
            for name in (entry.model, *entry.aliases)
        )
        assert [name for name, count in names.items() if count > 1] == []


@pytest.mark.parametrize(
    ("name", "model", "prices", "above"),
    [
        (
            "anthropic/claude-haiku-4-5",
            "claude-haiku-4-5-20251001",
            ("1.000000000", "0.100000000", "1.250000000", "5.000000000"),
            None,
        ),
        (
            "openai/gpt-5.5-2026-04-23",
            "gpt-5.5",
            ("5.000000000", "0.500000000", None, "30.000000000"),
            272_000,
        ),
    ],
)
def test_startup_loads_the_bundled_catalog(
    client: TestClient, name: str, model: str, prices: tuple[str | None, ...], above: int | None
) -> None:
    price = client.get(f"{PRICING}/{name}", params={"at": "2026-12-29T00:00:00Z"}).json()

    assert (price["model"], price["origin"]) == (model, "catalog")
    per_million = price["prices_per_million"]
    assert prices == tuple(
        per_million[key] for key in ("input", "cached_input", "cache_write", "output")
    )
    assert (price["long_context"] or {}).get("above_input_tokens") == above


def test_catalog_version_is_loaded_once(
    client: TestClient, migrated_database_url: str, provider: str
) -> None:
    version = _load(migrated_database_url, _entry(provider))
    _load(migrated_database_url, _entry(provider, model="m2"), version=version)

    assert _history(client, provider) == [("m1", "catalog", "2026-01", None)]


def test_new_catalog_version_closes_the_previous_price(
    client: TestClient, migrated_database_url: str, provider: str
) -> None:
    _load(migrated_database_url, _entry(provider))
    _load(migrated_database_url, _entry(provider, effective_from=MAR))

    assert _history(client, provider) == [
        ("m1", "catalog", "2026-03", None),
        ("m1", "catalog", "2026-01", MAR_OUT),
    ]


def test_catalog_leaves_out_what_admin_prices_cover(
    client: TestClient, migrated_database_url: str, provider: str
) -> None:
    body = _entry(provider, aliases=["a1"])
    assert client.post(PRICING, json=body).status_code == 201

    _load(
        migrated_database_url,
        _entry(provider, effective_from=MAR),
        _entry(provider, model="m2", aliases=["a1"], effective_from=MAR),
        _entry(provider, model="m3", effective_from=MAR),
    )

    assert _history(client, provider) == [
        ("m1", "admin", "2026-01", None),
        ("m3", "catalog", "2026-03", None),
    ]


def test_catalog_loads_when_the_database_becomes_ready(
    server_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(catalog, "RETRY_SECONDS", 0.05)
    with temporary_database(server_database_url) as url, admin_client(url) as client:
        assert client.get("/health").status_code == 200
        command.upgrade(alembic_config(url), "head")
        log_in(client, create_admin(url))

        deadline = time.monotonic() + 10
        while not client.get(
            PRICING, params={"provider": "openai", "include_history": "true"}
        ).json()["data"]:
            assert time.monotonic() < deadline, "the catalog was not loaded"
            time.sleep(0.05)
