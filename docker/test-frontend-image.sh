#!/usr/bin/env bash
# Starts a built dashboard image in front of a stand-in backend and checks it.
# Usage: docker/test-frontend-image.sh <image>
set -euo pipefail

image="$1"
name="qorvexa-dashboard-test-$$"

cleanup() {
    status=$?
    [ "$status" -eq 0 ] || docker logs "$name" 2>&1 | tail -30 || true
    docker rm -f "$name" "$name-backend" >/dev/null 2>&1 || true
    docker network rm "$name" >/dev/null 2>&1 || true
    exit "$status"
}
trap cleanup EXIT

fail() {
    echo "FAIL: $1" >&2
    exit 1
}

is_healthy() { [ "$(docker inspect -f '{{.State.Health.Status}}' "$name")" = healthy ]; }

docker network create "$name" >/dev/null
# It answers with what it received, so the test can see what the dashboard forwards.
docker run -d --name "$name-backend" --network "$name" --entrypoint node "$image" -e "
require('node:http').createServer((q, r) => r.end('backend got ' + q.url)).listen(8000)" >/dev/null
docker run -d --name "$name" --network "$name" --read-only --cap-drop ALL \
    --health-interval 1s -p 127.0.0.1::3000 \
    -e QORVEXA_BACKEND_URL="http://$name-backend:8000" "$image" >/dev/null
for _ in $(seq 60); do
    if is_healthy; then break; fi
    sleep 0.5
done
is_healthy || fail "the container is not healthy"
url="http://$(docker port "$name" 3000/tcp)"

[ "$(docker exec "$name" id -u)" != 0 ] || fail "the server runs as root"

page=$(curl -fsS "$url/login")
script=$(grep -o '/_next/static/[^"]*\.js' <<<"$page" | head -1)
curl -fsS -o /dev/null "$url$script" || fail "the static files are not served"
curl -fsS -o /dev/null "$url/qorvexa-mark.svg" || fail "the public files are not served"

forwarded=$(curl -fsS "$url/api/v1/health?a=b")
[ "$forwarded" = "backend got /api/v1/health?a=b" ] || fail "the backend is not reached: $forwarded"

# The address of the browser, not the one that the server listens on inside the container.
location=$(curl -fsS -o /dev/null -D - -H 'Host: qorvexa.example' "$url/settings/projects" |
    tr -d '\r' | sed -n 's/^location: //Ip')
case "$location" in
/login*) ;;
http://qorvexa.example/login*) ;;
*) fail "a visitor without a session goes to '$location'" ;;
esac

docker stop --timeout 10 "$name" >/dev/null
code=$(docker inspect -f '{{.State.ExitCode}}' "$name")
[ "$code" -eq 0 ] || [ "$code" -eq 143 ] || fail "the server did not stop cleanly: exit code $code"

echo "OK: healthy, not root, serves its files and forwards to the backend"
