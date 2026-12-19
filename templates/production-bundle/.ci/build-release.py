"""Build only affected images. The sole stdout result is the release manifest."""
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

impact = runpy.run_path(".github/scripts/ci-impact.py")
SHA = re.compile("[0-9a-f]{40}")
REF = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9.:/_-]*@sha256:[0-9a-f]{64}")
UNAVAILABLE = (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError)


def command(*args):
    return subprocess.check_output(args, text=True, timeout=30, stderr=subprocess.PIPE).strip()


def approved(base, branch, names):
    repo = os.environ["GITHUB_REPOSITORY"]
    query = f"repos/{repo}/actions/workflows/ci.yml/runs?event=push&head_sha={base}&per_page=100"
    data = json.loads(command("gh", "api", query))
    if data["total_count"] != 1:
        return None
    run, = data["workflow_runs"]
    if not (run["path"] == ".github/workflows/ci.yml" and run["event"] == "push"
            and run["repository"]["full_name"] == repo and run["head_branch"] == branch
            and run["head_sha"] == base and run["run_attempt"] == 1
            and run["status"] == "completed" and run["conclusion"] == "success"):
        return None
    run_id = str(int(run["id"]))
    jobs = json.loads(command("gh", "api", f"repos/{repo}/actions/runs/{run_id}/attempts/1/jobs?per_page=100"))
    deploy, = [job for job in jobs["jobs"] if job["name"] == "production / deploy"]
    if not (deploy["head_sha"] == base and deploy["conclusion"] == "success"
            and any(s["name"] == "Record verified release" and s["conclusion"] == "success"
                    for s in deploy["steps"])):
        return None
    with tempfile.TemporaryDirectory() as directory:
        command("gh", "run", "download", run_id, "--dir", directory,
                "--name", "verified-release-1", "--repo", repo)
        bundle = json.loads((Path(directory) / "release.json").read_text())
    if (bundle["revision"] != base or set(bundle) != {"revision", "images", "revisions"}
            or any(not isinstance(bundle[k], dict) or set(bundle[k]) != names for k in ("images","revisions"))
            or not all(REF.fullmatch(v) for v in bundle["images"].values())
            or not all(SHA.fullmatch(v) for v in bundle["revisions"].values())):
        return None
    return bundle


def selection(paths, config):
    if os.getenv("CI_SKIP_INDEPENDENT_DEPLOY") == "true":
        return impact["deployment_images"](paths, config)
    return {entry["name"] for entry in impact["classify"](paths, *config)["images"]}


def previous(config, names, changed):
    branch = os.environ["DEFAULT_BRANCH"]
    base = os.environ.get("BASE_SHA", "")
    if (os.getenv("GITHUB_EVENT_NAME") != "push" or os.getenv("GITHUB_RUN_ATTEMPT") != "1"
            or os.getenv("GITHUB_REF") != "refs/heads/" + branch or not SHA.fullmatch(base)
            or command("git", "rev-parse", "HEAD^1") != base):
        return None
    if changed == names:
        return None
    # Cross only consecutive commits with no inputs to this release.
    for _ in range(10):
        parents = command("git", "show", "-s", "--format=%P", base).split()
        if not parents:
            break
        parent = parents[0]
        paths = command("git", "diff", "--no-renames", "--name-only", "-z", parent, base, "--")
        earlier = impact["classify"](paths.split("\0")[:-1], *config)
        if not (earlier["documentation"] or (earlier["exclusion"] and os.getenv("CI_SKIP_INDEPENDENT_DEPLOY") == "true")):
            break
        base = parent
    return approved(base, branch, names), changed


def main():
    config = impact["read_config"]()
    names = {entry["name"] for _, entry in config[2]}
    head = os.environ["GITHUB_SHA"]
    if not names or not SHA.fullmatch(head) or command("git", "rev-parse", "HEAD") != head:
        sys.exit("Expected configured components and the exact checked out commit")
    isolated = os.getenv("CI_ISOLATE_COMPONENTS") == "true"
    paths = impact["changed_paths"]()
    if isolated and not paths:
        sys.exit("Cannot establish the deployment range")
    expected = selection(paths, config)
    try:
        prior, changed = previous(config, names, expected) or (None, names)
    except UNAVAILABLE:
        prior, changed = None, names
    if isolated and expected != names and (not prior or expected != changed):
        sys.exit("Partial release needs a verified previous manifest")
    images, revisions = {}, {}
    for name in sorted(names):
        if prior and name not in changed:
            ref, source = prior["images"][name], prior["revisions"][name]
            try:
                command("bash", ".ci/verify-image.sh", name, ref, source)
            except UNAVAILABLE:
                if isolated:
                    sys.exit(f"{name}: cannot verify the unchanged image")
                print(f"{name}: registry proof unavailable", file=sys.stderr)
            else:
                images[name], revisions[name] = ref, source
                print(f"{name}: reused verified {source}", file=sys.stderr)
                continue
        print(f"{name}: building {head}", file=sys.stderr)
        ref = subprocess.check_output(["bash", ".ci/build-component.sh", name, head], text=True).strip()
        if not REF.fullmatch(ref):
            sys.exit(f"Invalid digest reference for {name}")
        images[name], revisions[name] = ref, head
    print(json.dumps(dict(revision=head, images=images, revisions=revisions), separators=(",", ":")))


if __name__ == "__main__":
    main()
