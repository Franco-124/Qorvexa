# Reliability suite

It runs the real SDK against the real backend and PostgreSQL while parts of the platform fail, and checks two things: the
application never notices, and each record is stored once or counted as lost.

| Failure | Expected |
|---|---|
| Backend down or silent, then back | Every record is stored once |
| Database down or silent, then back | The backend stays up; every record is stored once |
| The answer to a batch is lost | The SDK sends it again; totals do not change |
| Backend restart | Every record is stored once |
| Full queue | New records are dropped and counted |
| Malformed requests | `4xx` or per-record rejections; the backend keeps working |
| Unknown model | The cost is `unavailable` |
| The application ends, with or without a backend | Same output and exit code; queued records are sent if there is a backend |

From the root of the repository, with [uv](https://docs.astral.sh/uv/) and a PostgreSQL user that can create databases:

```bash
QORVEXA_TEST_DATABASE_URL=postgresql+asyncpg://qorvexa:qorvexa@localhost:5432/qorvexa \
  uv run --project reliability pytest reliability
```

[`link.py`](link.py) is the TCP link that the tests break. CI runs the suite when the backend or the SDK changes.
