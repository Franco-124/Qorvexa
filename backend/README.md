# Qorvexa backend

FastAPI modular monolith that serves the ingestion, management and analytics API of
[Qorvexa](https://github.com/Franco-124/Qorvexa). The contract it implements is
[`docs/API_CONTRACTS.md`](../docs/API_CONTRACTS.md); its structure is described in
[`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md#42-backend).

> **Status:** pre-alpha, being built in Phase 2. Today it holds the package, its settings and CI.

## Configuration

Environment variables only. Variables added by later work units are documented here as they land.

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `QORVEXA_DATABASE_URL` | yes | — | PostgreSQL URL, `postgresql+asyncpg://user:password@host:5432/db` |
| `QORVEXA_LOG_LEVEL` | no | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |

## Development

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
cd backend
uv sync                    # create .venv with the dev dependencies
uv run pytest              # tests
uv run ruff check .        # lint
uv run ruff format --check .
uv run mypy                # strict type check (app and tests)
```

CI runs the same commands against a PostgreSQL 16 service ([`backend.yml`](../.github/workflows/backend.yml)).
