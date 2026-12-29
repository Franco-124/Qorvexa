#!/bin/sh
# Prepares the database, then starts the server. Any failure stops the start.
set -eu

# Other commands, such as `qorvexa-admin bootstrap`, run as they are.
if [ "$1" = "uvicorn" ]; then
    if [ "${QORVEXA_RUN_MIGRATIONS:-true}" = "true" ]; then
        alembic upgrade head
    fi
    qorvexa-admin bootstrap
fi

exec "$@"
