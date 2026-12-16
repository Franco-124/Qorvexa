# Qorvexa Python SDK

Python SDK for [Qorvexa](https://github.com/Franco-124/Qorvexa), self-hosted observability for LLM applications and
AI agents: cost, tokens, latency, errors and nested execution traces.

> **Status:** pre-alpha. The package is being built in Phase 1; the public API it will expose is specified in
> [`docs/SDK_API.md`](../../docs/SDK_API.md).

## Development

Requires [uv](https://docs.astral.sh/uv/) and Python 3.10+.

```bash
cd sdk/python
uv sync                    # create .venv with the dev dependencies
uv run pytest              # tests
uv run ruff check .        # lint
uv run ruff format --check .
uv run mypy                # strict type check (src and tests)
```

CI runs the same commands on Python 3.10–3.13 ([`sdk.yml`](../../.github/workflows/sdk.yml)).
