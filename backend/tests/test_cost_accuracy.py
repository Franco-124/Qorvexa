"""Costs of every supported model, compared with amounts worked out without the cost engine.

The amounts come from the price tables of the providers, read on 2026-12-29, not from the bundled
catalog. A wrong price in the catalog, a wrong formula and a rounding error all fail here.

- https://platform.claude.com/docs/en/about-claude/pricing (5-minute cache writes)
- https://developers.openai.com/api/docs/pricing (standard processing, 30-minute cache writes)

Example, claude-opus-5-6 with the short prompt, in USD per million tokens:
    12345 x 4 + 6789 x 0.20 + 1234 x 5 + 567 x 20 = 68247.8, so the call costs 0.0682478.

When a catalog changes a price, work out its amounts again from the provider's table.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

import pytest

from app.pricing.catalog import bundled_catalogs
from tests.reader import reader, timed_span


@dataclass(frozen=True)
class Tokens:
    uncached: int
    cached: int
    cache_write: int
    output: int

    def usage(self, *, cached: bool, cache_write: bool) -> dict[str, int | None]:
        """What the provider reports. Kinds of tokens that it does not bill apart are unknown."""
        return {
            "input_tokens": self.uncached + self.cached + self.cache_write,
            "cached_input_tokens": self.cached if cached else None,
            "cache_write_input_tokens": self.cache_write if cache_write else None,
            "output_tokens": self.output,
        }


SHORT = Tokens(uncached=12_345, cached=6_789, cache_write=1_234, output=567)
# Over every long-prompt limit, so models with a long-prompt price pay it for all the tokens.
LONG = Tokens(uncached=123_457, cached=234_567, cache_write=12_345, output=4_321)

Row = tuple[str, str, str, str]  # provider, reported model, cost of SHORT, cost of LONG

CACHE_READS_AND_WRITES: list[Row] = [
    ("anthropic", "claude-fable-5-2", "0.1351378000", "1.3308594000"),
    ("anthropic", "claude-mythos-5-2", "0.1351378000", "1.3308594000"),
    ("anthropic", "claude-fable-5-1", "0.1689222500", "1.6635742500"),
    ("anthropic", "claude-mythos-5-1", "0.1689222500", "1.6635742500"),
    ("anthropic", "claude-fable-5", "0.1740140000", "1.8394995000"),
    ("anthropic", "claude-mythos-5", "0.1740140000", "1.8394995000"),
    ("anthropic", "claude-opus-5-6", "0.0682478000", "0.6888864000"),
    ("anthropic", "claude-opus-5-5", "0.0682478000", "0.6888864000"),
    ("anthropic", "claude-opus-5", "0.0870070000", "0.9197497500"),
    ("anthropic", "claude-opus-4-8", "0.0870070000", "0.9197497500"),
    ("anthropic", "claude-opus-4-7", "0.0870070000", "0.9197497500"),
    ("anthropic", "claude-opus-4-6", "0.0870070000", "0.9197497500"),
    ("anthropic", "claude-sonnet-5-6", "0.0341239000", "0.3444432000"),
    ("anthropic", "claude-sonnet-5-5", "0.0341239000", "0.3444432000"),
    ("anthropic", "claude-sonnet-5", "0.0348028000", "0.3678999000"),
    ("anthropic", "claude-sonnet-4-6", "0.0522042000", "0.5518498500"),
    ("anthropic", "claude-haiku-5-5", "0.0017401400", "0.0919749750"),
    ("anthropic", "claude-haiku-4-5-20251001", "0.0174014000", "0.1839499500"),
    ("anthropic", "claude-haiku-4-5", "0.0174014000", "0.1839499500"),
    ("openai", "gpt-6.3-astra", "0.1364956000", "2.6691256000"),
    ("openai", "gpt-6.2-astra", "0.1364956000", "2.6691256000"),
    ("openai", "gpt-6-astra", "0.1740140000", "3.5709740000"),
    ("openai", "gpt-6.2-sol", "0.0341239000", "0.6672814000"),
    ("openai", "gpt-6.1-sol", "0.0341239000", "0.6672814000"),
    ("openai", "gpt-6-sol", "0.0348028000", "0.7141948000"),
    ("openai", "gpt-6.1-terra", "0.0170619500", "0.3336407000"),
    ("openai", "gpt-6-luna", "0.0017401400", "0.0357097400"),
    ("openai", "gpt-5.6-sol", "0.0898420000", "1.8178945000"),
    ("openai", "gpt-5.6", "0.0898420000", "1.8178945000"),
    ("openai", "gpt-5.6-terra", "0.0359368000", "0.7271578000"),
    ("openai", "gpt-5.6-luna", "0.0035936800", "0.0727157800"),
]

CACHE_READS_ONLY: list[Row] = [
    ("openai", "gpt-5.5", "0.0882995000", "1.7870320000"),
    ("openai", "gpt-5.5-2026-04-23", "0.0882995000", "1.7870320000"),
    ("openai", "gpt-5.4", "0.0441497500", "0.8935160000"),
    ("openai", "gpt-5.4-2026-03-05", "0.0441497500", "0.8935160000"),
    ("openai", "gpt-5.4-mini", "0.0132449250", "0.1388885250"),
    ("openai", "gpt-5.4-mini-2026-03-17", "0.0132449250", "0.1388885250"),
    ("openai", "gpt-5.2", "0.0328893250", "0.3391967250"),
    ("openai", "gpt-5.2-2025-12-11", "0.0328893250", "0.3391967250"),
]

NO_CACHE_PRICES: list[Row] = [
    ("openai", "gpt-5.5-pro", "0.7131000000", "23.3888100000"),
    ("openai", "gpt-5.5-pro-2026-04-23", "0.7131000000", "23.3888100000"),
    ("openai", "gpt-5.4-pro", "0.7131000000", "23.3888100000"),
    ("openai", "gpt-5.4-pro-2026-03-05", "0.7131000000", "23.3888100000"),
    ("openai", "gpt-5.2-pro", "0.5229840000", "8.5036770000"),
    ("openai", "gpt-5.2-pro-2025-12-11", "0.5229840000", "8.5036770000"),
]

EXPECTED = [
    (row, billed)
    for rows, billed in (
        (CACHE_READS_AND_WRITES, {"cached": True, "cache_write": True}),
        (CACHE_READS_ONLY, {"cached": True, "cache_write": False}),
        (NO_CACHE_PRICES, {"cached": False, "cache_write": False}),
    )
    for row in rows
]


def test_every_name_in_the_catalogs_has_an_expected_cost() -> None:
    supported = {
        (entry.provider, name)
        for catalog in bundled_catalogs()
        for entry in catalog.prices
        for name in (entry.model, *entry.aliases)
    }

    assert {(provider, model) for (provider, model, *_), _ in EXPECTED} == supported


@pytest.mark.parametrize(("tokens", "column"), [(SHORT, 2), (LONG, 3)], ids=["short", "long"])
def test_stored_costs_are_exact(migrated_database_url: str, tokens: Tokens, column: int) -> None:
    """From the ingestion API to the traces API, through the database."""
    now = datetime.now(UTC).isoformat()
    root = timed_span(name="root", start_time=now, end_time=now)
    calls = [
        timed_span(
            name=model,
            kind="llm",
            trace_id=root["trace_id"],
            parent_span_id=root["span_id"],
            start_time=now,
            end_time=now,
            llm={"provider": provider, "model": model, "usage": tokens.usage(**billed)},
        )
        for (provider, model, *_), billed in EXPECTED
    ]
    with reader(migrated_database_url) as admin:
        admin.add(root, *calls)
        spans = admin.get(f"/api/v1/traces/{root['trace_id']}/spans")["data"]

    costs = {
        (span["provider"], span["name"]): (span["cost"]["source"], span["cost"]["amount"])
        for span in spans
        if span["kind"] == "llm"
    }
    assert costs == {(row[0], row[1]): ("calculated", row[column]) for row, _ in EXPECTED}
