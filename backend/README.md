# Qorvexa backend

FastAPI modular monolith that serves the ingestion, management and analytics API of
[Qorvexa](https://github.com/Franco-124/Qorvexa). The contract it implements is
[`docs/API_CONTRACTS.md`](../docs/API_CONTRACTS.md); its structure is described in
[`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md#42-backend).

> **Status:** pre-alpha, being built in Phase 2. Today it serves the health endpoints only.

## Configuration

Environment variables only. Variables added by later work units are documented here as they land.

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `QORVEXA_DATABASE_URL` | yes | — | PostgreSQL URL, `postgresql+asyncpg://user:password@host:5432/db` |
| `QORVEXA_LOG_LEVEL` | no | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |

Logs are JSON lines on stdout with the request's `request_id`. API keys and bearer credentials are redacted;
request bodies are never logged.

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

Tests that need a real database run only when `QORVEXA_TEST_DATABASE_URL` points at one, for example:

```bash
QORVEXA_TEST_DATABASE_URL=postgresql+asyncpg://qorvexa:qorvexa@localhost:5432/qorvexa uv run pytest
```

Run the server:

```bash
QORVEXA_DATABASE_URL=postgresql+asyncpg://qorvexa:qorvexa@localhost:5432/qorvexa \
  uv run uvicorn --factory app.main:create_app --port 8000
```

CI runs the same commands against a PostgreSQL 16 service ([`backend.yml`](../.github/workflows/backend.yml)).
