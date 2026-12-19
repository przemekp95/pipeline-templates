#!/usr/bin/env bash
set -euo pipefail

readonly revision="${GITHUB_SHA:?A checkout revision is required}"
readonly repository="${GITHUB_REPOSITORY:?A repository is required}"
readonly branch="${DEFAULT_BRANCH:?A default branch is required}"
manifest=$(mktemp)
trap 'rm -- "$manifest"' EXIT

format=$(python3 - "$manifest" "$revision" <<'PY'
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
        isinstance(bundle, dict) and set(bundle) in ({"revision", "images"}, {"revision", "images", "revisions"})
        and re.fullmatch(r"[0-9a-f]{40}", revision)
        and bundle["revision"] == revision
        and isinstance(images, dict) and images
        and ("revisions" not in bundle or (
            isinstance(bundle["revisions"], dict) and bundle["revisions"].keys() == images.keys()
            and all(isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha)
                    for sha in bundle["revisions"].values())
        ))
        and all(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", component)
                and isinstance(image, str) and image_pattern.fullmatch(image)
                for component, image in images.items())
    ):
        raise ValueError
except (KeyError, ValueError):
    sys.exit("Invalid release bundle. Expected the current revision and immutable component image references.")

Path(manifest).write_text(json.dumps(bundle) + "\n", encoding="utf-8")
print("components" if "revisions" in bundle else "legacy")
PY
)

require_current_revision() {
    local current
    current=$(gh api --method GET "repos/$repository/commits" -f sha="$branch" -f per_page=1 --jq '.[0].sha')
    if [[ "$current" != "$revision" ]]; then
        echo 'The default branch advanced. The release was not promoted.' >&2
        return 1
    fi
}

unchanged_manifest() {
    if [[ $(sha256sum "$manifest") != "$fingerprint" ]]; then
        echo "The release bundle changed during $1." >&2
        return 1
    fi
}

select_components() {
    local state=
    if [[ -f .ci/inspect-components.sh ]]; then
        state=$(timeout 60s bash .ci/inspect-components.sh "$1" "$manifest") || state=
    fi
    python3 - "$manifest" 3<<< "$state" <<'PY'
import json
import os
import sys

with open(sys.argv[1], encoding="utf-8") as source:
    bundle = json.load(source)
try:
    with os.fdopen(3, encoding="utf-8") as report:
        state = json.load(report)
    if not isinstance(state, dict) or not state.keys() <= bundle["images"].keys():
        raise ValueError
except ValueError:
    state = {}

def reusable(component, image):
    actual = state.get(component)
    return (isinstance(actual, dict) and actual.get("image") == image
            and actual.get("revision") == bundle["revisions"][component]
            and all(actual.get(check) is True for check in ("healthy", "configMatches", "serviceMatches")))

selected = sorted(name for name, image in bundle["images"].items() if not reusable(name, image))
if os.getenv("CI_ISOLATE_COMPONENTS") == "true":
    for name in selected:
        if bundle["revisions"][name] != bundle["revision"]:
            sys.exit(f"{name}: deployment outside the selected release refused")
print(json.dumps(selected, separators=(",", ":")))
PY
}

deploy_components() {
    local environment=$1 script=$2 subset
    subset=$(select_components "$environment")
    unchanged_manifest "$environment inspection"
    require_current_revision
    local prep='' status=0
    if [[ $environment == staging && -f .ci/prepare-smoke.sh ]]; then
        bash .ci/prepare-smoke.sh &
        prep=$!
    fi
    bash "$script" "$manifest" "$subset" || status=$?
    if [[ -n $prep ]]; then wait "$prep" || status=$?; fi
    if (( status != 0 )); then return "$status"; fi
    unchanged_manifest "$environment"
    bash .ci/verify-release.sh "$revision" "$environment" "$manifest" | python3 -c '
import json
import sys

with open(sys.argv[1], encoding="utf-8") as source:
    expected = json.load(source)
try:
    if json.load(sys.stdin) != expected:
        raise ValueError
except ValueError:
    sys.exit(f"Unexpected component revisions or digests on {sys.argv[2]}.")
' "$manifest" "$environment"
    unchanged_manifest "$environment verification"
}

if [[ $format == legacy && ${CI_ISOLATE_COMPONENTS:-} == true ]]; then
    echo 'Component revisions required for isolation.' >&2
    exit 1
fi
fingerprint=$(sha256sum "$manifest")
require_current_revision
if [[ $format == components ]]; then
    deploy_components staging .ci/stage-release.sh
    require_current_revision
    deploy_components production .ci/promote-staged-release.sh
    require_current_revision
else
    bash .ci/stage-release.sh "$manifest"
    unchanged_manifest staging
    require_current_revision
    bash .ci/promote-staged-release.sh "$manifest"
    observed=$(bash .ci/verify-release.sh "$revision")
    if [[ "$observed" != "$revision" ]]; then
        echo 'Production did not report the expected revision.' >&2
        exit 1
    fi
fi
printf 'Staging and production verified for revision %s.\n' "$revision"
