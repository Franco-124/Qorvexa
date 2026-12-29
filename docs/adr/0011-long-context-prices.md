# 0011. Two price tiers for long prompts

- **Status:** Accepted (2026-12-29)
- **Date:** 2026-12-29
- **Spec:** §8.2, §8.3, §8.6. Amends [ADR 0004](0004-cost-accounting.md)

## Context

ADR 0004 gives each model one set of prices. Providers now charge more for long prompts: on 2026-12-29 Claude Haiku 5.5
costs five times more above 100,000 input tokens, and several GPT models cost twice as much for input above 272,000. In
both cases the higher price applies to **every** token of the call, and cached tokens count toward the length. With one
price, those calls would be stored as `calculated` with an amount well below the real one, and costs never change later.

ADR 0004 also calls the full input price an "upper bound" when a cache price is missing. That is wrong for cache writes,
which usually cost more than input.

## Decision

- A price record may have one **long-context tier**: a threshold and its own input, output, cached-input and cache-write
  prices. Threshold, input and output are all present or all absent.
- When `input_tokens` is **greater than** the threshold, every token of the call uses the tier. Otherwise the base prices
  apply. The rest of the calculation in ADR 0004 is unchanged.
- A cache price missing in the tier falls back to the **tier's** input price and makes the cost `estimated`.
- An `estimated` cost is an approximation, not an upper bound. This replaces that wording in ADR 0004.
- `cost_method` stays `v1`: no cost has been stored before this change, and records without a tier give the same result.
- Cache writes keep one price per tier. When a provider has one per lifetime, the catalog uses its default lifetime.

## Consequences

- Long calls get their real cost and stay reproducible from usage, price record and method.
- Migration `0002` adds nullable columns, so existing records keep their meaning.
- Cache writes with a longer lifetime than the default are priced too low, because usage does not report the lifetime.
- A provider with three or more tiers needs a new decision.

## Alternatives considered

- **Price long calls at the base price and mark them `estimated`:** the amount shown would be known to be too low.
- **Mark long calls `unavailable`:** no wrong amount, but the most expensive calls would be missing from every total.
- **A separate table of tiers:** supports any number of tiers, but adds a join to ingestion for a case no provider has.
