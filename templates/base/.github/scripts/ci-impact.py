import json
import os
from pathlib import Path
import re
import subprocess
import sys


CHECKS = {"playwright", "integration", "backup"}
GLOBAL_FILE = re.compile(
    r"(?:Dockerfile(?:\..+)?|.+\.Dockerfile|(?:docker-)?compose(?:\..+)?\.ya?ml|"
    r"package(?:-lock)?\.json|npm-shrinkwrap\.json|pnpm-(?:lock|workspace)\.ya?ml|yarn\.lock|"
    r"composer\.(?:json|lock)|uv\.lock|poetry\.lock|go\.(?:mod|sum)|Cargo\.(?:toml|lock)|"
    r"\.dockerignore|\.nvmrc|\.php-version)"
)
GLOBAL_PREFIXES = (".github/", ".codex/", ".ci/")


def valid_path(value):
    return (isinstance(value, str) and value != "" and not value.startswith("/")
            and ".." not in value.split("/") and not any(ord(char) < 32 for char in value))


def paths(values, allow_root=False):
    if not isinstance(values, list) or not all(
        valid_path(value) and (allow_root or value.rstrip("/") != ".") for value in values
    ):
        raise ValueError(f"Invalid repository paths: {values!r}")
    return values


def matches(path, patterns):
    return any(pattern == "." or (path.startswith(pattern) if pattern.endswith("/")
                                 else path == pattern) for pattern in patterns)


def read_config():
    config = json.loads(Path(".github/ci-impact.json").read_text())
    documentation = paths(config["documentation"])
    rules = []
    for rule in config["rules"]:
        if not isinstance(rule["checks"], list) or not set(rule["checks"]) <= CHECKS:
            raise ValueError(f"Unknown checks: {rule['checks']!r}")
        rules.append((paths(rule["paths"]), set(rule["checks"])))

    image_config = Path(".github/ci-images.json")
    images = []
    names = set()
    if image_config.exists():
        for image in json.loads(image_config.read_text())["images"]:
            name = image["name"]
            path = image["health_path"]
            if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name) or name in names:
                raise ValueError(f"Invalid or duplicate image name: {name!r}")
            if (not all(valid_path(image[key]) for key in ("context", "dockerfile"))
                or type(image["port"]) is not int or not 1 <= image["port"] <= 65535
                or not isinstance(path, str) or not path.startswith("/")
                or any(ord(char) < 32 for char in path)):
                raise ValueError(f"Invalid smoke settings for image {name}")
            names.add(name)
            image_paths = paths(image["paths"], allow_root=True)
            if not image_paths:
                raise ValueError(f"No source paths configured for image {name}")
            matrix_entry = {key: image[key] for key in ("name", "context", "dockerfile", "port", "health_path")}
            images.append((image_paths, matrix_entry))
        if not images:
            raise ValueError("ci-images.json must define at least one smoke-tested image")
    separate = paths(config.get("separateDeployments", []))
    if any(not re.fullmatch(r"[a-zA-Z0-9_-]+/(?:[a-zA-Z0-9_.-]+/)+", path)
           for path in separate):
        raise ValueError("Expected nested directories for separateDeployments")
    return documentation, rules, images, separate


def changed_paths():
    if os.getenv("GITHUB_EVENT_NAME") not in {"pull_request", "push"}:
        return None
    base, head = os.getenv("BASE_SHA", ""), os.getenv("GITHUB_SHA", "")
    if not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (base, head)):
        return None
    result = subprocess.run(
        ["git", "diff", "--no-renames", "--name-only", "-z", base, head, "--"],
        capture_output=True, check=False,
    )
    if result.returncode:
        return None
    return [os.fsdecode(path) for path in result.stdout.split(b"\0") if path]


TIMING_FILES = {
    ".github/scripts/report-pr-main.cjs",
    ".github/scripts/report-pr-main.test.cjs",
    ".github/scripts/report-pr-main.test.mjs",
    ".github/workflows/pr-main-timing.yml",
}


def classify(changes, documentation, rules, images, separate=()):
    plan = verification_plan(changes, documentation, rules, images)
    plan["exclusion"] = ""
    if not changes or not all(valid_path(path) for path in changes):
        return plan
    if any(matches(path, patterns) for path in changes for patterns, _ in images):
        return plan
    candidates = set(changes)
    if os.getenv("CI_SKIP_DOCS_DEPLOY") == "true":
        candidates = {path for path in candidates
                      if not verification_plan([path], documentation, rules, images)["documentation"]}
    if not candidates:
        return plan
    if candidates <= TIMING_FILES:
        plan["exclusion"] = "timing"
    elif all(matches(path, separate) or path in TIMING_FILES for path in candidates):
        plan["exclusion"] = "separate"
    return plan


def deployment_images(changes, config):
    # Only deployment can omit verified non-runtime inputs. CI still sees the entire diff.
    if changes:
        changes = [path for path in changes if not classify([path], *config)["exclusion"]]
        if not changes:
            return set()
    return {entry["name"] for entry in classify(changes, *config)["images"]}


def verification_plan(changes, documentation, rules, images):
    def full(reason):
        return {"documentation": False, "scope": "full", "reason": reason, "checks": sorted(CHECKS),
                "images": [entry for _, entry in images]}

    if not changes or not all(valid_path(path) for path in changes):
        return full("manual, scheduled, or unavailable diff")
    docs_only = True
    checks = set()
    selected_images = set()
    for path in changes:
        if path.startswith(GLOBAL_PREFIXES) or GLOBAL_FILE.fullmatch(path.rsplit("/", 1)[-1]):
            return full("shared pipeline, dependency or container configuration")
        selected_rules = [required for patterns, required in rules if matches(path, patterns)]
        if (not selected_rules and matches(path, documentation) and path.endswith(".md")
                and not any(matches(path, patterns) for patterns, _ in images)):
            continue
        if not selected_rules:
            return full("unmapped paths")
        docs_only = False
        checks.update(set().union(*selected_rules))
        selected_images.update(entry["name"] for patterns, entry in images if matches(path, patterns))

    return {"documentation": docs_only, "scope": "targeted", "reason": "mapped paths", "checks": sorted(checks),
            "images": [entry for _, entry in images if entry["name"] in selected_images]}


def main():
    plan = classify(changed_paths(), *read_config())
    print(json.dumps(plan, ensure_ascii=True))
    output_path = os.getenv("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            print("exclusion=" + plan["exclusion"], file=output)
            print("documentation=" + str(plan["documentation"]).lower(), file=output)
            for check in sorted(CHECKS):
                print(f"{check}={str(check in plan['checks']).lower()}", file=output)
            print(f"images={json.dumps(plan['images'], ensure_ascii=True)}", file=output)
    summary_path = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            checks = ", ".join(plan["checks"]) or "none"
            images = ", ".join(entry["name"] for entry in plan["images"]) or "none"
            print(f"## Pipeline plan\n\n"
                  f"- Scope: {plan['scope']} ({plan['reason']})\n"
                  f"- Deployment exclusion candidate: {plan['exclusion'] or 'none'}\n"
                  f"- Base verification: always\n"
                  f"- Additional checks: {checks}\n"
                  f"- Images to build and smoke-test: {images}", file=summary)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"Invalid impact plan: {error}")
