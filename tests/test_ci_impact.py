import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "templates/base/.github/scripts/ci-impact.py"


class ImpactPlanTest(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.test")
        self.write(".github/ci-impact.json", json.dumps({
            "documentation": ["docs/"],
            "rules": [
                {"paths": ["web/"], "checks": ["playwright"]},
                {"paths": ["api/"], "checks": ["integration"]},
                {"paths": ["db/migrations/"], "checks": ["integration", "backup"]},
                {"paths": ["shared/"], "checks": ["playwright", "integration"]},
            ],
        }))
        self.write(".github/ci-images.json", json.dumps({
            "images": [
                {"name": name, "paths": paths, "context": directory,
                 "dockerfile": f"{directory}/Dockerfile", "port": 80, "health_path": "/health"}
                for name, directory, paths in [
                    ("web", "web", ["web/", "shared/"]),
                    ("api", "api", ["api/", "db/", "shared/"]),
                ]
            ],
        }))
        self.write("api/service", "before")
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def write(self, name, content="fixture"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "--allow-empty", "-qm", "Fixture")
        return self.git("rev-parse", "HEAD")

    def invoke(self, before=None, event="pull_request"):
        head = self.commit()
        env = {**os.environ, "GITHUB_EVENT_NAME": event,
               "BASE_SHA": self.base if before is None else before, "GITHUB_SHA": head,
               "GITHUB_OUTPUT": str(self.root / ".git/outputs"),
               "GITHUB_STEP_SUMMARY": str(self.root / ".git/summary")}
        return subprocess.run(["python3", str(SCRIPT)], cwd=self.root,
                              env=env, text=True, capture_output=True)

    def plan(self, before=None, event="pull_request"):
        result = self.invoke(before, event)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def assert_selection(self, plan, checks, images):
        self.assertEqual(set(plan["checks"]), set(checks))
        self.assertEqual([image["name"] for image in plan["images"]], images)

    def test_docs_only_keeps_the_base_gate_only(self):
        self.write("docs/adr/example.md")
        self.assert_selection(self.plan(), [], [])

    def test_frontend_and_shared_changes_select_their_consumers(self):
        self.write("web/page")
        first = self.plan()
        self.assert_selection(first, ["playwright"], ["web"])
        lines = (self.root / ".git/outputs").read_text().splitlines()
        outputs = dict(line.split("=", 1) for line in lines)
        self.assertEqual(outputs["playwright"], "true")
        self.assertEqual(outputs["integration"], "false")
        self.assertEqual(json.loads(outputs["images"]), first["images"])
        self.assertEqual(first["images"][0], {
            "name": "web", "context": "web", "dockerfile": "web/Dockerfile",
            "port": 80, "health_path": "/health",
        })
        self.write("shared/library")
        self.assert_selection(self.plan(), ["playwright", "integration"], ["web", "api"])

    def test_migrations_use_db_integration_backup_and_the_affected_image(self):
        self.write("db/migrations/0001.sql")
        self.assert_selection(self.plan(), ["integration", "backup"], ["api"])

    def test_renamed_file_keeps_its_old_impact(self):
        (self.root / "docs").mkdir()
        self.git("mv", "api/service", "docs/service")
        self.assert_selection(self.plan(), ["integration"], ["api"])

    def test_unknown_paths_lockfiles_or_missing_history_use_everything(self):
        self.write("unknown-area/config")
        self.assert_selection(self.plan(), ["playwright", "integration", "backup"], ["web", "api"])
        self.git("reset", "--hard", self.base)
        self.write("web/pnpm-lock.yaml")
        self.assert_selection(self.plan(), ["playwright", "integration", "backup"], ["web", "api"])
        self.git("reset", "--hard", self.base)
        self.write("docs/guide.md")
        self.assert_selection(self.plan(before="0" * 40), ["playwright", "integration", "backup"], ["web", "api"])
        self.assert_selection(self.plan(event="workflow_dispatch"), ["playwright", "integration", "backup"], ["web", "api"])

    def test_invalid_config_fails_instead_of_skipping_checks(self):
        self.write(".github/ci-impact.json",
                   '{"documentation": [], "rules": [{"paths": ["web/"], "checks": ["typo"]}]}')
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("typo", result.stderr)
