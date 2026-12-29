#!/usr/bin/env bash
# Starts a built backend image with an empty database and checks it.
# Usage: docker/test-backend-image.sh <image>
set -euo pipefail

image="$1"
max_bytes=$((250 * 1000 * 1000))
name="qorvexa-image-test-$$"
database_url="postgresql+asyncpg://qorvexa:qorvexa@$name-db:5432/qorvexa"

cleanup() {
    status=$?
    [ "$status" -eq 0 ] || docker logs "$name" 2>&1 | tail -30 || true
    docker rm -f "$name" "$name-db" >/dev/null 2>&1 || true
    docker network rm "$name" >/dev/null 2>&1 || true
    exit "$status"
}
trap cleanup EXIT

fail() {
    echo "FAIL: $1" >&2
    exit 1
}

wait_until() {
    for _ in $(seq 60); do
        if "${@:2}" >/dev/null 2>&1; then return; fi
        sleep 0.5
    done
    fail "$1"
}

is_healthy() { [ "$(docker inspect -f '{{.State.Health.Status}}' "$name")" = healthy ]; }

# The unpacked files, whatever the image store of this Docker counts as size.
size=$(docker run --rm --user 0 --entrypoint du "$image" -sxb / | cut -f1)
[ "$size" -lt "$max_bytes" ] || fail "the image has $size bytes, the limit is $max_bytes"

docker network create "$name" >/dev/null
docker run -d --name "$name-db" --network "$name" -e POSTGRES_USER=qorvexa \
    -e POSTGRES_PASSWORD=qorvexa -e POSTGRES_DB=qorvexa postgres:16-alpine >/dev/null
# Over TCP: while the database is being created, the server only listens on its socket.
wait_until "the database did not start" docker exec "$name-db" pg_isready -h 127.0.0.1 -U qorvexa

if docker run --rm --network "$name" -e QORVEXA_DATABASE_URL="$database_url" "$image" \
    >/dev/null 2>&1; then
    fail "the server started without an admin"
fi

docker run -d --name "$name" --network "$name" --read-only --cap-drop ALL \
    --health-interval 1s -e QORVEXA_DATABASE_URL="$database_url" \
    -e QORVEXA_ADMIN_EMAIL=admin@example.com -e QORVEXA_ADMIN_PASSWORD=only-for-this-test \
    "$image" >/dev/null
wait_until "the container is not healthy" is_healthy

[ "$(docker exec "$name" id -u)" != 0 ] || fail "the server runs as root"
docker exec "$name" python -c "
import json, urllib.request
body = json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=5))
assert body['database'] == 'ok', body
" || fail "the server does not reach the database"
prices=$(docker exec "$name-db" psql -U qorvexa -tAc "SELECT count(*) FROM pricing_records")
[ "$prices" -gt 0 ] || fail "the bundled prices are not in the image"

docker stop --timeout 10 "$name" >/dev/null
code=$(docker inspect -f '{{.State.ExitCode}}' "$name")
[ "$code" -eq 0 ] || fail "the server did not stop cleanly: exit code $code"

echo "OK: $size bytes, healthy, not root"
