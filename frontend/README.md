# Qorvexa dashboard

Next.js dashboard of [Qorvexa](https://github.com/Franco-124/Qorvexa). Its structure is described in
[`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md#43-dashboard) and its visual identity in
[`assets/brand/README.md`](../assets/brand/README.md).

> **Status:** pre-alpha, being built in Phase 3. Today it has the login, logout and password change, projects and their settings, API keys, pricing, the design tokens, base components and the API proxy.

## Configuration

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `QORVEXA_BACKEND_URL` | no | `http://localhost:8000` | Origin (scheme, host and port, without a path) of the backend that receives `/api/*`. Read when the server runs, not when it is built |

## Development

Requires Node.js 22+ and [pnpm](https://pnpm.io/).

```bash
cd frontend
pnpm install
pnpm dev          # http://localhost:3000, with the backend on port 8000
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

## Container image

[`docker/frontend.Dockerfile`](../docker/frontend.Dockerfile) builds an image that runs as a non-root user and works with a
read-only file system. From the repository root:

```bash
docker build -f docker/frontend.Dockerfile -t qorvexa-frontend frontend
docker/test-frontend-image.sh qorvexa-frontend   # start it with a stand-in backend and check it
```

CI runs the same checks ([`frontend.yml`](../.github/workflows/frontend.yml)).
