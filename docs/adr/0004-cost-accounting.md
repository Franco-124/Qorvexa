# 0004. Cost accounting and pricing registry

- **Status:** Accepted (2026-12-15), amended by [ADR 0011](0011-long-context-prices.md)
- **Date:** 2026-12-15
- **Spec:** §7.4, §7.5, §8

## Context

Providers report usage differently. OpenAI's `prompt_tokens` **includes** cached tokens and `completion_tokens`
**includes** reasoning tokens. Anthropic's `input_tokens` **excludes** cache reads and cache writes, which are reported
separately and priced differently. Prices change over time and historical costs must not move.

## Decision

**Normalized usage** (all values `null` when unknown, never defaulted to 0):

| Field | Definition |
|---|---|
| `input_tokens` | **All** input tokens, including cached reads and cache writes |
| `cached_input_tokens` | Subset of `input_tokens` read from cache |
| `cache_write_input_tokens` | Subset of `input_tokens` written to cache |
| `output_tokens` | **All** output tokens, including reasoning |
| `reasoning_tokens` | Subset of `output_tokens` |

Provider adapters convert raw usage into this shape (for Anthropic: `input = input + cache_read + cache_creation`).

**Pricing registry** — append-only table of price records, each with provider, model, aliases, prices per 1M tokens for
input / cached input / cache write / output (`NUMERIC`), currency, `effective_from`, `effective_to`, source and catalog version.
A default catalog ships in the repository as versioned JSON; operators add records through the admin API.
**Records are never updated**: a price change closes the old record (`effective_to`) and inserts a new one.

**Calculation** — at ingest time, using the record effective at the span's `start_time`:

```text
uncached = input_tokens - cached_input_tokens - cache_write_input_tokens
cost = uncached * input_price + cached_input_tokens * cached_price
     + cache_write_input_tokens * cache_write_price + output_tokens * output_price   (all / 1_000_000)
```

**Cost source precedence:** `provider_reported` > `calculated` > `estimated` > `unavailable`.

- `estimated`: a needed price dimension is missing (for example, no cached price) and the full input price is used as an upper bound.
- `unavailable`: unknown model, or `input_tokens` / `output_tokens` is `null`. The amount is `null`, never `0`.

Each span stores `cost_amount`, `cost_currency`, `cost_source`, `pricing_record_id` and `cost_method` (`v1`).

## Consequences

- Every calculated cost is reproducible from stored usage + pricing record + method (§8.4).
- Model matching is exact on `model` or an explicit alias; dated snapshots (for example `gpt-4.1-mini-2025-04-14`) need an alias in the catalog. No fuzzy matching, no invented prices.
- Spans ingested before a price exists stay `unavailable`. Recomputing them is a post-MVP admin action that will only touch `unavailable` spans.
- MVP currency is USD only; the field exists for later.

## Alternatives considered

- **Calculate at query time:** historical results would change whenever the registry changes.
- **Mutable price rows:** breaks reproducibility.
- **Prefix/fuzzy model matching:** silently prices a model with another model's price.
