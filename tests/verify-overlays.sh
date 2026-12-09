#!/usr/bin/env bash
set -euo pipefail

catalog_root="$PWD"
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

cp "$catalog_root/templates/production/.ci/deliver-production.sh" .ci/
cat > .ci/deploy-production.sh <<'DEPLOY'
set -eu
printf '%s\n%s\n' "$1" "$2" > deployed
DEPLOY
cat > .ci/verify-production.sh <<'VERIFY'
set -eu
printf '%s\n' "${OBSERVED_REVISION:-$1}"
VERIFY
PRODUCTION_IMAGE="ghcr.io/example/app@sha256:$(printf '%064d' 1)"
GITHUB_SHA="$(printf '%040d' 1)"
export PRODUCTION_IMAGE GITHUB_SHA
bash .ci/deliver-production.sh
printf '%s\n%s\n' "$PRODUCTION_IMAGE" "$GITHUB_SHA" | diff -u - deployed
if OBSERVED_REVISION="$(printf '%040d' 2)" bash .ci/deliver-production.sh > production-mismatch.log 2>&1; then
    echo "Production accepted a healthy service on the wrong revision." >&2
    exit 1
fi
grep -F 'did not report the expected revision' production-mismatch.log
if PRODUCTION_IMAGE=ghcr.io/example/app:latest bash .ci/deliver-production.sh > production-tag.log 2>&1; then
    echo "Production accepted a mutable tag." >&2
    exit 1
fi
grep -F 'Expected an immutable image reference' production-tag.log

fixture="$1/npm-monorepo"
mkdir -p "$fixture"/{apps/{web,admin},packages/shared}
cp -R "$catalog_root/templates/npm-docker-prune/." "$fixture/"
cp -R "$catalog_root/templates/docker-smoke/.ci" "$fixture/"
cd "$fixture"

printf '{"name":"example-monorepo","private":true,"packageManager":"npm@%s","workspaces":["apps/*","packages/*"]}\n' "$(npm --version)" > package.json
cat > apps/web/package.json <<'JSON'
{
  "name": "@example/web",
  "version": "1.0.0",
  "dependencies": {"@example/shared": "*"},
  "scripts": {"build": "mkdir -p dist && cp server.cjs dist/server.cjs"}
}
JSON
printf '{"name":"@example/admin","version":"1.0.0"}\n' > apps/admin/package.json
printf '{"name":"@example/shared","version":"1.0.0","main":"index.cjs"}\n' > packages/shared/package.json
printf "module.exports = 'ready';\n" > packages/shared/index.cjs
cat > apps/web/server.cjs <<'JS'
const assert = require('node:assert/strict');
const { createServer } = require('node:http');
const ready = require('@example/shared');
assert.equal(process.getuid(), 1000);
createServer((request, response) => {
  response.writeHead(request.url === '/health' ? 200 : 404);
  response.end(ready);
}).listen(8080, '0.0.0.0');
JS
npm install --package-lock-only --ignore-scripts --offline
SMOKE_PORT=8080 SMOKE_PATH=/health bash .ci/docker-smoke.sh

old_lock=$(sha256sum package-lock.json)
npm version 1.0.1 --workspace @example/admin --no-git-tag-version --ignore-scripts
test "$old_lock" != "$(sha256sum package-lock.json)"
if ! docker build --progress=plain . > rebuild.log 2>&1; then
    cat rebuild.log >&2
    exit 1
fi
for stage in '[build-dependencies ' '[production-dependencies ' '[build '; do
    id=$(awk -v stage="$stage" 'index($0, stage) && /RUN .*npm / { print $1; exit }' rebuild.log)
    if [[ -z "$id" ]] || ! grep -Fxq "$id CACHED" rebuild.log; then
        echo "Expected a cache hit after changing @example/admin for $stage" >&2
        cat rebuild.log >&2
        exit 1
    fi
done
printf 'npm Docker prune: readiness and three rebuild cache hits verified.\n'
