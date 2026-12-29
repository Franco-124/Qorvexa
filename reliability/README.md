# Reliability suite

It runs the real SDK against the real backend and PostgreSQL while parts of the platform fail, and checks two things: the
application never notices, and each record is stored once or counted as lost.

From the root of the repository, with [uv](https://docs.astral.sh/uv/) and a PostgreSQL user that can create databases:

```bash
QORVEXA_TEST_DATABASE_URL=postgresql+asyncpg://qorvexa:qorvexa@localhost:5432/qorvexa \
  uv run --project reliability pytest reliability
```

[`link.py`](link.py) is the TCP link that the tests break. CI runs the suite when the backend or the SDK changes.
