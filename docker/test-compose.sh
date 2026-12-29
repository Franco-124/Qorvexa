#!/usr/bin/env bash
# Installs Qorvexa with docker-compose.yml and .env.example, as a user does, and checks it.
# It has its own project, ports, volume and image tag, so it does not touch an installation on this machine.
# Usage: docker/test-compose.sh [command...]
#   The command runs against the installation, before it is removed.
set -euo pipefail
cd "$(dirname "$0")/.."

work=$(mktemp -d)
export COMPOSE_PROJECT_NAME="qorvexa-test-$$"
export QORVEXA_DASHBOARD_PORT=13000 QORVEXA_API_PORT=18000 QORVEXA_VERSION=test
dashboard="http://localhost:$QORVEXA_DASHBOARD_PORT"

export COMPOSE_ENV_FILES="$work/env" # also for the command of the caller

compose() { docker compose "$@"; }

cleanup() {
    status=$?
    [ "$status" -eq 0 ] || compose logs --tail 40 || true
    compose down --volumes >/dev/null 2>&1 || true
    rm -rf "$work"
    exit "$status"
}
trap cleanup EXIT

fail() {
    echo "FAIL: $1" >&2
    exit 1
}

# request <method> <path> [json]: through the dashboard, like a browser
request() {
    curl -fsS -X "$1" -b "$work/cookies" -c "$work/cookies" -H "Origin: $dashboard" \
        -H 'X-Qorvexa-CSRF: 1' -H 'Content-Type: application/json' ${3:+-d "$3"} \
        "$dashboard/api/v1$2"
}

cp .env.example "$work/env"
if compose config >/dev/null 2>&1; then fail "it accepts an .env without passwords"; fi
sed -i.bak -e "s/^POSTGRES_PASSWORD=.*/&$(openssl rand -hex 24)/" \
    -e 's/^QORVEXA_ADMIN_EMAIL=.*/&admin@example.com/' \
    -e 's/^QORVEXA_ADMIN_PASSWORD=.*/&only-for-this-test/' "$work/env"

compose up -d --build --wait --wait-timeout 120

for service in "frontend 3000" "backend 8000"; do
    # shellcheck disable=SC2086
    address=$(compose port $service)
    [[ "$address" == 127.0.0.1:* ]] || fail "$service listens on $address"
done
[ -z "$(compose ps postgres --format '{{range .Publishers}}{{if .PublishedPort}}x{{end}}{{end}}')" ] ||
    fail "the database is reachable from the host"

request POST /auth/login '{"email":"admin@example.com","password":"only-for-this-test"}' >/dev/null
request POST /projects '{"name":"Kept"}' >/dev/null

# The data must survive new containers.
compose down
compose up -d --wait --wait-timeout 120
request GET /projects | grep -q '"Kept"' || fail "the project or the session was lost"

echo "OK: installed, reachable only from this machine, and it keeps its data"

if [ $# -gt 0 ]; then
    QORVEXA_E2E_DASHBOARD="$dashboard" QORVEXA_E2E_API="http://localhost:$QORVEXA_API_PORT" \
        QORVEXA_E2E_EMAIL=admin@example.com QORVEXA_E2E_PASSWORD=only-for-this-test "$@"
fi
