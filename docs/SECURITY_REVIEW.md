# Security review before v0.1.0

- **Date:** 2026-12-29, on `main` after #166
- **Method:** a reading of the auth, ingestion and proxy code, requests against a new Docker Compose installation, and an audit of
  the dependencies. The maintainers did it; it is not an external audit.
- **Threats and controls:** [ARCHITECTURE §7.1](ARCHITECTURE.md#71-security)

## What was checked

| Area | Result |
|---|---|
| Authentication | Every endpoint except health and login answers `401` without a session or key. A key does not open the admin API, nor a session the ingestion |
| Isolation | Traces, keys and the seven analytics endpoints never show the data of another project. Each one has a test |
| CSRF | Changes without the header, or from another or a `null` origin, answer `403`. The API allows no cross-origin request |
| Session | The cookie is `HttpOnly` and `SameSite=Lax`, and `Secure` when the public URL is HTTPS |
| Limits | The sixth login in a minute from one address, or for one email, answers `429`, also with a false `X-Forwarded-For`. A body over 1 MiB answers `413` |
| Proxy of the dashboard | No path can change the host that receives the request |
| Secrets | The database has Argon2id and hashes. Passwords, keys and rejected payloads do not appear in the logs |
| Containers | The backend and dashboard run without root, with a read-only disk and no capabilities. Ports listen on `127.0.0.1` |
| Dependencies | `pip-audit` and `pnpm audit` found no known vulnerability |

## Fixed

| Finding | Severity | Change |
|---|---|---|
| Another site could show the dashboard in a frame, and nothing limited an injected script | Medium | Content Security Policy with a nonce for each page, `X-Frame-Options`, `nosniff` and `Referrer-Policy` |
| A browser or proxy could store API responses, and one of them has a new API key | Low | `Cache-Control: no-store` on every response |
| Dependabot only watched the GitHub Actions | Low | It also watches Python, npm and the Docker images |
| Only one analytics endpoint had an isolation test | Low | One test for each endpoint |

## Accepted for v0.1.0

| Risk | Why |
|---|---|
| All visitors share the login limit for each address, because the backend sees the address of the dashboard or proxy. Someone who can reach the login can use it up and delay the admin | Trusting `X-Forwarded-For` would let an attacker avoid the limit. An open session keeps working |
| Responses that go through the dashboard have the internal address of the backend, `http://backend:8000`, in `x-middleware-rewrite` | Next.js adds it, and the name only works inside the Docker network. With the proxy of [DEPLOYMENT §4](DEPLOYMENT.md#4-open-it-to-a-network), `/api` does not go through the dashboard |
| Styles allow `unsafe-inline` | The charts set `style` attributes. Scripts do not allow it |
