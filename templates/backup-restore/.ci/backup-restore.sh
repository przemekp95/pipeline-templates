#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

image=${POSTGRES_IMAGE:-postgres:17-alpine}
work=$(mktemp -d)
source_db=
restore_db=
cleanup() {
    local result=$?
    for container in "$source_db" "$restore_db"; do
        if [[ -n "$container" ]]; then
            if (( result != 0 )); then
                docker logs "$container" >&2 || true
            fi
            docker rm -fv "$container" >/dev/null || true
        fi
    done
    rm -rf -- "$work"
}
trap cleanup EXIT

start_database() {
    docker run --detach --network none \
        --env POSTGRES_HOST_AUTH_METHOD=trust --env POSTGRES_DB=fixture "$image"
}

wait_for_database() {
    for ((attempt = 0; attempt < 45; attempt++)); do
        if docker exec "$1" pg_isready -h 127.0.0.1 -U postgres -d fixture >/dev/null; then
            return
        fi
        sleep 1
    done
    echo "The isolated PostgreSQL instance did not start." >&2
    return 1
}

source_db=$(start_database)
restore_db=$(start_database)
wait_for_database "$source_db"
wait_for_database "$restore_db"
docker exec -i "$source_db" psql -X -v ON_ERROR_STOP=1 -U postgres -d fixture < backup-seed.sql
docker exec "$source_db" pg_dump --format=custom -U postgres -d fixture > "$work/fixture.dump"
docker exec -i "$restore_db" pg_restore --exit-on-error --single-transaction --no-owner --no-acl \
    -U postgres -d fixture < "$work/fixture.dump"
docker exec -i "$restore_db" psql -X -v ON_ERROR_STOP=1 -U postgres -d fixture < backup-verify.sql
echo "PostgreSQL backup restored and fixture data verified."
