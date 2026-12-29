# Dashboard image. Build it from the repository root:
#   docker build -f docker/frontend.Dockerfile -t qorvexa-frontend frontend

FROM node:22-trixie-slim AS build
ENV NEXT_TELEMETRY_DISABLED=1 COREPACK_ENABLE_DOWNLOAD_PROMPT=0
WORKDIR /app
RUN corepack enable
# Dependencies first: they change less often than the code.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

FROM node:22-trixie-slim
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin qorvexa
WORKDIR /app
# Owned by root, so the server cannot change its own code. The standalone server does not include
# the static files.
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
# QORVEXA_BACKEND_URL is read when the server starts, so one image works with any backend.
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
USER 10001
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000/login').then((r) => process.exit(r.ok ? 0 : 1), () => process.exit(1))"]
CMD ["node", "server.js"]
