#!/usr/bin/env bash
set -euo pipefail

fixture="$1/docker"
mkdir -p "$fixture"
cp -R templates/docker-smoke/. templates/backup-restore/. "$fixture/"
cd "$fixture"

mkdir app
cat > app/Dockerfile <<'DOCKERFILE'
FROM nginx:alpine
RUN printf 'ready\n' > /usr/share/nginx/html/ready
DOCKERFILE

SMOKE_DOCKERFILE=app/Dockerfile SMOKE_CONTEXT=app SMOKE_PORT=80 SMOKE_PATH=/ready bash .ci/docker-smoke.sh
if SMOKE_DOCKERFILE=app/Dockerfile SMOKE_CONTEXT=app SMOKE_PORT=80 SMOKE_PATH=/missing bash .ci/docker-smoke.sh > docker-smoke.log 2>&1; then
    echo "Missing readiness endpoint passed smoke verification." >&2
    exit 1
fi
grep -F 'HTTP 404' docker-smoke.log

bash .ci/backup-restore.sh
sed -i "s/second row/unexpected value/" .ci/backup-seed.sql
if bash .ci/backup-restore.sh > backup-restore.log 2>&1; then
    echo "A failed data assertion passed backup verification." >&2
    exit 1
fi
grep -F 'Restored fixture data did not match' backup-restore.log
