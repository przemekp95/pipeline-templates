#!/usr/bin/env bash
set -euo pipefail

image=${PRODUCTION_IMAGE:?A tested image digest is required}
revision=${GITHUB_SHA:?A checkout revision is required}
if [[ ! "$image" =~ ^[[:alnum:]][[:alnum:].:/_-]*@sha256:[0-9a-f]{64}$ || ! "$revision" =~ ^[0-9a-f]{40}$ ]]; then
    echo "Expected an immutable image reference and full Git revision." >&2
    exit 1
fi

bash .ci/deploy-production.sh "$image" "$revision"
observed=$(bash .ci/verify-production.sh "$revision")
if [[ "$observed" != "$revision" ]]; then
    echo "The ready production service did not report the expected revision." >&2
    exit 1
fi
printf 'Deployment and readiness verified for revision %s.\n' "$revision"
