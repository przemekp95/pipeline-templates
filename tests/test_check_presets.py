import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


BASE = Path(__file__).resolve().parents[1] / "templates/base"


class PresetTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.test")
        shutil.copytree(BASE, self.root, dirs_exist_ok=True)
        self.write(".github/ci-impact.json", json.dumps({
            "documentation": ["docs/"],
            "rules": [{"paths": ["api/"], "checks": ["integration"]},
                      {"paths": ["web/"], "checks": ["playwright"]}],
        }))
        self.write(".codex/check-presets.json", json.dumps({
            "quick": [["./record", "quick"]],
            "checks": {"integration": [["./record", "api"]],
                       "playwright": [["./record", "web"]]},
            "full_covers": ["integration"],
            "presets": {"release-check": [["./record", "fail"], ["./record", "unexpected"]]},
        }))
        self.write("record", "#!/bin/sh\necho \"$1\"\n[ \"$1\" != fail ]\n")
        self.write(".codex/verify", "#!/bin/sh\n./record full\n")
        for entry in ("record", ".codex/verify"):
            (self.root / entry).chmod(0o755)
        self.write("api/service", "before")
        self.git("add", ".")
        self.git("commit", "-qm", "Fixture")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True)

    def write(self, name, content="fixture"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def invoke(self, *args):
        entry = self.root / ".codex/check"
        return subprocess.run([str(entry), *args], cwd=self.root, text=True, capture_output=True)

    def test_plan_and_changed_use_staged_unstaged_and_untracked_paths(self):
        self.write("api/service", "after")
        self.git("add", "api/service")
        self.write("api/service", "after again")
        self.write("web/new")
        result = self.invoke("plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual(plan["files"], ["api/service", "web/new"])
        self.assertEqual(plan["checks"], ["integration", "playwright"])
        self.assertEqual(self.invoke("changed").stdout.splitlines(), ["quick", "api", "web"])

    def test_fallback_keeps_only_extras_not_covered_by_full(self):
        self.assertEqual(self.invoke("changed", "--base", "missing-ref").stdout.splitlines(),
                         ["full", "web"])

    def test_quick_default_full_and_named_failure(self):
        self.assertEqual(self.invoke().stdout.splitlines(), ["quick"])
        self.assertEqual(self.invoke("full").stdout.splitlines(), ["full"])
        failed = self.invoke("release-check")
        self.assertEqual(failed.returncode, 1)
        self.assertEqual(failed.stdout.splitlines(), ["fail"])
