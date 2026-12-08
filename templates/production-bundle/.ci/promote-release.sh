#!/usr/bin/env bash
set -euo pipefail

readonly revision="${GITHUB_SHA:?A checkout revision is required}"
readonly repository="${GITHUB_REPOSITORY:?A repository is required}"
readonly branch="${DEFAULT_BRANCH:?A default branch is required}"
manifest=$(mktemp)
trap 'rm -- "$manifest"' EXIT

python3 - "$manifest" "$revision" <<'PY'
import json
import os
from pathlib import Path
import re
import sys

manifest, revision = sys.argv[1:]
image_pattern = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9.:/_-]*@sha256:[0-9a-f]{64}")
try:
    bundle = json.loads(os.environ["RELEASE_BUNDLE"])
    images = bundle.get("images") if isinstance(bundle, dict) else None
    if not (
        isinstance(bundle, dict) and set(bundle) == {"revision", "images"}
        and re.fullmatch(r"[0-9a-f]{40}", revision)
        and bundle["revision"] == revision
        and isinstance(images, dict) and images
        and all(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", component)
                and isinstance(image, str) and image_pattern.fullmatch(image)
                for component, image in images.items())
    ):
        raise ValueError
except (KeyError, ValueError):
    sys.exit("Invalid release bundle. Expected the current revision and immutable component image references.")

Path(manifest).write_text(json.dumps(bundle) + "\n", encoding="utf-8")
PY

require_current_revision() {
    local current
    current=$(gh api --method GET "repos/$repository/commits" -f sha="$branch" -f per_page=1 --jq '.[0].sha')
    if [[ "$current" != "$revision" ]]; then
        echo 'The default branch advanced. The release was not promoted.' >&2
        return 1
    fi
}

fingerprint=$(sha256sum "$manifest")
require_current_revision
bash .ci/stage-release.sh "$manifest"
if [[ $(sha256sum "$manifest") != "$fingerprint" ]]; then
    echo 'The release bundle changed during staging.' >&2
    exit 1
fi
require_current_revision
bash .ci/promote-staged-release.sh "$manifest"
observed=$(bash .ci/verify-release.sh "$revision")
if [[ "$observed" != "$revision" ]]; then
    echo 'Production did not report the expected revision.' >&2
    exit 1
fi
printf 'Staging and production verified for revision %s.\n' "$revision"
