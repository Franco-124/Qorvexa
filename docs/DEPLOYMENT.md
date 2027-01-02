# Deployment

How to install and operate Qorvexa on one machine with Docker Compose. Run every command from the root of the repository.

## 1. Requirements

- Docker Engine with Docker Compose 2.20 or later.
- The three services use about 200 MB of memory when idle. Queries and building the images need more.
- Ports `3000` (dashboard) and `8000` (ingestion) free on the machine. Both can be changed.

Qorvexa does not connect to the internet while it runs. Only the installation does, to download or build the images.

## 2. Install

```bash
git clone https://github.com/Franco-124/Qorvexa.git
cd Qorvexa
cp .env.example .env      # then set the three required values
docker compose up -d --wait
```

The first start downloads the images, creates the tables, loads the bundled prices and creates the admin. Open
<http://localhost:3000>, log in, create a project under **Settings > Projects** and a key under **Settings > API keys**, which
also shows how to connect the SDK.

## 3. Settings

They are in `.env`. After a change, run `docker compose up -d`.

| Variable | Default | Meaning |
|---|---|---|
| `POSTGRES_PASSWORD` | required | Password of the bundled database. Letters and digits only. To change it later, see [§8](#8-troubleshooting) |
| `QORVEXA_ADMIN_EMAIL`, `QORVEXA_ADMIN_PASSWORD` | required | The admin that the first start creates. The password needs 12 to 128 characters. They have no effect once the admin exists |
| `QORVEXA_PUBLIC_URL` | `http://localhost:3000` | Where users open the dashboard. The backend refuses changes that come from any other origin |
| `QORVEXA_BIND_ADDRESS` | `127.0.0.1` | Address of the machine that the two ports listen on |
| `QORVEXA_DASHBOARD_PORT`, `QORVEXA_API_PORT` | `3000`, `8000` | The two ports |
| `QORVEXA_RETENTION_DAYS` | `30` | Days that telemetry is kept in projects without their own setting. `0` keeps it forever |
| `QORVEXA_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |
| `QORVEXA_INGEST_RATE_PER_KEY` | `200` | Ingestion requests per second and API key |
| `QORVEXA_ANALYTICS_TIMEOUT_SECONDS` | `10` | Longest time of each query of the charts |
| `QORVEXA_VERSION` | `latest` | Version of the published images. `.env.example` sets the newest one. `latest` exists from `0.1.0` on |

There is no CORS setting. The browser only talks to the dashboard, which forwards `/api` to the backend.

## 4. Open it to a network

Only the machine itself can connect by default. To let others in, keep that and put a reverse proxy with TLS in front. Without
TLS, passwords, sessions and API keys travel in the clear.

1. Set the public address in `.env` and run `docker compose up -d`:

   ```bash
   QORVEXA_PUBLIC_URL=https://qorvexa.example.com
   ```

2. Send `/api/` to the backend and everything else to the dashboard. With [Caddy](https://caddyserver.com/), which also gets
   the certificate, this is the whole `Caddyfile`:

   ```text
   qorvexa.example.com {
       handle /api/* {
           reverse_proxy 127.0.0.1:8000
       }
       handle {
           reverse_proxy 127.0.0.1:3000
       }
   }
   ```

3. Give the SDK the same address: `QORVEXA_ENDPOINT=https://qorvexa.example.com`.

Applications on the same machine can keep using `http://localhost:8000`. An application in another container reaches the
backend through the network of this project (`qorvexa_default`) at `http://backend:8000`.

All visitors share the login limit for each address, because the backend sees the address of the proxy. The limit for each
email still works.

## 5. Back up and restore

Everything is in the database: projects, keys (as hashes), prices and telemetry. Keep a copy of `.env` too, in a safe place.

**Back up** while Qorvexa runs:

```bash
docker compose exec -T postgres pg_dump -U qorvexa -Fc qorvexa > qorvexa.dump
```

**Restore** into this or a new installation. It replaces all the data that is there:

```bash
docker compose up -d --wait postgres
docker compose stop backend frontend
docker compose exec -T postgres dropdb -U qorvexa --force --if-exists qorvexa
docker compose exec -T postgres createdb -U qorvexa qorvexa
docker compose exec -T postgres pg_restore -U qorvexa -d qorvexa --exit-on-error < qorvexa.dump
docker compose up -d --wait
```

A copy from an older version works: the backend applies the missing migrations when it starts. The admin is the one of the
copy, with its password.

## 6. Upgrade

Migrations only go forward, so make a backup first. To go back, check out the older version and restore that backup.

```bash
docker compose exec -T postgres pg_dump -U qorvexa -Fc qorvexa > before-upgrade.dump
git pull                  # then set QORVEXA_VERSION in .env to the new version
docker compose up -d --wait
```

To run the code of the repository instead of a published version, add `--build`.

New prices come with new versions. They never change the cost of calls that are already stored.

**Compatibility.** Before `1.0`, use the same version of the backend and the dashboard. An SDK works with any backend that
accepts its `schema_version`, which is `1` in every version so far. Stay on PostgreSQL 16: a newer major version cannot
read the volume of an older one, so it needs a backup and a restore.

## 7. Operate

| Task | Command |
|---|---|
| State and health of the services | `docker compose ps` |
| Logs, as one JSON object per line | `docker compose logs -f backend` |
| Health of the backend and its database | `curl http://localhost:8000/api/v1/health` |
| Stop, and keep the data | `docker compose down` |
| Remove everything, **with the data** | `docker compose down --volumes` |

Each container keeps up to 30 MB of logs. They have identifiers, never prompts, completions, passwords or keys. The services
start again after a failure or a restart of the machine, unless you stopped them.

Telemetry older than its retention is deleted once a day. PostgreSQL reuses that space, so the disk stops growing but does not
shrink.

To run the migrations yourself, set `QORVEXA_RUN_MIGRATIONS` to `false` in the `environment` of the backend and run
`docker compose run --rm backend alembic upgrade head` before each start of a new version.

## 8. Troubleshooting

**`required variable ... is missing a value`.** Set it in `.env`. Compose needs the three required values on every start.

**The backend is not healthy.** `docker compose logs backend` has the reason. The usual ones are an admin password with fewer
than 12 characters, and a database password that changed.

**`password authentication failed`.** The database keeps the password of its first start. Change it there to the one in
`.env`:

```bash
docker compose exec postgres psql -U qorvexa -c '\password qorvexa'
docker compose up -d --wait
```

**A port is in use.** Set `QORVEXA_DASHBOARD_PORT` or `QORVEXA_API_PORT`. With another dashboard port and a
`QORVEXA_PUBLIC_URL` of your own, change the port there too.

**The login works, but every change fails with `403`.** `QORVEXA_PUBLIC_URL` is not the address in the browser. Scheme, host
and port must be equal: `http://127.0.0.1:3000` is not `http://localhost:3000`.

**The login succeeds and then asks again.** `QORVEXA_PUBLIC_URL` starts with `https`, but the page was opened with `http`, so
the browser does not send the session.

**The admin password is lost.** Put a new one in `.env`, delete the admin and let the backend create it again. The projects,
prices and telemetry stay:

```bash
docker compose exec postgres psql -U qorvexa \
  -c 'UPDATE pricing_records SET created_by = NULL WHERE created_by IS NOT NULL' \
  -c 'DELETE FROM users'
docker compose up -d --force-recreate --wait backend
```

**No traces arrive.** Check that the key belongs to the project that you are looking at, that the time range includes now, and
that `QORVEXA_ENDPOINT` is right from where the application runs. Inside a container, `localhost` is that container. The SDK
never raises errors: it logs them on the `qorvexa` logger. The guide has
[the messages and their causes](guides/INSTRUMENTATION.md#if-something-is-missing).

**Costs are `unavailable`.** The model has no price, or the provider did not report its tokens. Add the price under
**Settings > Pricing**. It applies to the calls that arrive from then on.
