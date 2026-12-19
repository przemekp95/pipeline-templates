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
        self.git("mv", "api/service", "docs/service.md")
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

    def test_decision_is_explicit_and_conservative(self):
        self.assertFalse(self.plan()["documentation"])
        self.write("docs/guide.md")
        self.assertTrue(self.plan()["documentation"])
        self.assertIn("documentation=true", (self.root / ".git/outputs").read_text())
        self.write("docs/active.js")
        self.assertFalse(self.plan()["documentation"])
        self.write("web/code")
        self.assertFalse(self.plan()["documentation"])
        self.assertFalse(self.plan(before="0"*40)["documentation"])

    def release(self, *args):
        import shutil
        helper = SCRIPT.parents[3] / "production-bundle/.ci/build-release.py"
        self.assertTrue(helper.is_file(), "missing selective build entry point")
        (self.root / ".ci").mkdir(exist_ok=True)
        (self.root / ".github/scripts").mkdir(exist_ok=True)
        shutil.copy(SCRIPT, self.root / ".github/scripts/ci-impact.py")
        for file, body in {
            ".ci/build-component.sh": 'echo "$1" >> .git/built; echo "registry/$1@sha256:' + 'b'*64 + '"',
            ".ci/verify-image.sh": 'test "$2" = "registry/$1@sha256:' + 'a'*64 + '" && test "$3" = "$OLD"',
            "gh": """#!/bin/bash
case "$1" in
 api) if [[ $2 == *attempts* ]]; then cat .git/jobs; else cat .git/run; fi ;;
 run) cp .git/approved "$5/release.json" ;;
 *) exit 1 ;;
esac""",
        }.items():
            self.write(file, body)
        (self.root / "gh").chmod(0o755)
        env = dict(os.environ, PATH=str(self.root)+":"+os.environ["PATH"], OLD="1"*40,
                   GITHUB_EVENT_NAME="push", GITHUB_REPOSITORY="example/project",
                   GITHUB_SHA=self.git("rev-parse","HEAD"), BASE_SHA=self.base,
                   GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1", DEFAULT_BRANCH="main")
        output = subprocess.check_output(["python3","-B",str(helper),*args],env=env,cwd=self.root,text=True)
        return json.loads(output)

    def test_selective_bundle_uses_only_confirmed_sources(self):
        self.write("docs/guide.md")
        self.base = self.commit()
        self.write("web/page")
        head = self.commit()
        approved_sha = self.git("rev-parse","HEAD~2")
        self.write(".git/run", json.dumps({"total_count":1,"workflow_runs":[{
            "id":12,"run_attempt":1,"head_sha":approved_sha,"event":"push","head_branch":"main",
            "path":".github/workflows/ci.yml","status":"completed","conclusion":"success",
            "repository":{"full_name":"example/project"}}]}))
        self.write(".git/jobs", json.dumps({"jobs":[{"name":"production / deploy","head_sha":approved_sha,
            "conclusion":"success","steps":[{"name":"Record verified release","conclusion":"success"}]}]}))
        prior = {"revision":approved_sha,"images":{k:"registry/"+k+"@sha256:"+"a"*64 for k in ("web","api")},
                 "revisions":{k:"1"*40 for k in ("web","api")}}
        self.write(".git/approved", json.dumps(prior))
        self.assertEqual(self.release()["revisions"], {"web":head,"api":"1"*40})
        self.assertEqual((self.root/".git/built").read_text(),"web\n")
        prior["images"]["api"] = "elsewhere/api@sha256:"+"a"*64
        self.write(".git/approved", json.dumps(prior))
        self.assertEqual(self.release()["revisions"], {"web":head,"api":head})
        self.write(".git/run", "{}")
        self.assertEqual(self.release()["revisions"], {"web":head,"api":head})

    def test_explicit_image_input_wins_over_documentation(self):
        config = json.loads((self.root / ".github/ci-images.json").read_text())
        config["images"][0]["paths"].append("docs/")
        self.write(".github/ci-images.json", json.dumps(config))
        self.base = self.commit()
        self.write("docs/rendered.md")
        plan = self.plan()
        self.assertFalse(plan["documentation"])
        self.assertEqual(plan["scope"], "full")

    def test_no_reuse_across_failed_promotion(self):
        self.write("web/page")
        head = self.commit()
        self.write(".git/approved", json.dumps({
            "revision":self.base,"images":{k:"registry/"+k+"@sha256:"+"a"*64 for k in ("web","api")},
            "revisions":{k:"1"*40 for k in ("web","api")}}))
        self.write(".git/jobs", json.dumps({"jobs":[]}))
        self.write(".git/run", json.dumps({"total_count":1,"workflow_runs":[{
            "id":12,"run_attempt":1,"head_sha":self.base,"event":"push","head_branch":"main",
            "path":".github/workflows/ci.yml","status":"completed","conclusion":"success",
            "repository":{"full_name":"example/project"}}]}))
        self.assertEqual(self.release()["revisions"], {"web":head,"api":head})

    def test_reporting_keeps_full_ci_and_mixed_changes_deploy(self):
        self.write(".github/scripts/report-pr-main.cjs")
        plan = self.plan(event="push")
        self.assertEqual(plan["exclusion"], "timing")
        self.assertEqual(plan["scope"], "full")
        self.assert_selection(plan, ["backup", "integration", "playwright"], ["web", "api"])
        self.assertEqual(self.plan(before="0"*40)["exclusion"], "")
        self.write("web/page")
        self.assertEqual(self.plan()["exclusion"], "")

    def test_detached_release_never_hides_image_inputs_or_renames(self):
        config = json.loads((self.root / ".github/ci-impact.json").read_text())
        config["separateDeployments"] = ["profiles/legal/", "web/profile/"]
        self.write(".github/ci-impact.json", json.dumps(config))
        self.base = self.commit()
        self.write("profiles/legal/a")
        self.assertEqual(self.plan()["exclusion"], "separate")
        self.write("web/profile/a")
        self.assertEqual(self.plan()["exclusion"], "")
        self.base = self.git("rev-parse","HEAD")
        self.git("mv","web/profile/a","profiles/legal/b")
        self.assertEqual(self.plan()["exclusion"], "")

    def test_strict_build_does_not_expand_partial_release_without_receipt(self):
        from unittest.mock import patch
        self.write("web/page")
        self.commit()
        with patch.dict(os.environ, CI_ISOLATE_COMPONENTS="true"):
            with self.assertRaises(subprocess.CalledProcessError):
                self.release()

    def test_partial_release_uses_runtime_changes_even_with_report_changes(self):
        import runpy
        impact = runpy.run_path(str(SCRIPT))
        checks = [(["web/"], {"playwright"})]
        images = [(["web/"], {"name":"web"}), (["api/"], {"name":"api"})]
        config = ([], checks, images, ["profiles/legal/"])
        files = ["web/page", "profiles/legal/page", ".github/scripts/report-pr-main.cjs"]
        self.assertEqual(impact["deployment_images"](files, config), {"web"})
        self.assertEqual(impact["deployment_images"](files+["unknown"], config), {"web","api"})
        self.assertEqual(impact["deployment_images"](files+[".github/workflows/ci.yml"], config), {"web","api"})

    def test_timing_and_docs_need_both_permissions(self):
        from unittest.mock import patch
        self.write(".github/scripts/report-pr-main.test.mjs")
        self.write("docs/guide.md")
        with patch.dict(os.environ, CI_SKIP_DOCS_DEPLOY="false"):
            self.assertEqual(self.plan()["exclusion"], "")
        with patch.dict(os.environ, CI_SKIP_DOCS_DEPLOY="true"):
            self.assertEqual(self.plan()["exclusion"], "timing")
            self.write("docs/runtime.json")
            self.assertEqual(self.plan()["exclusion"], "")

    def test_root_context_prevents_reporting_exemption(self):
        cfg = json.loads((self.root / ".github/ci-images.json").read_text())
        cfg["images"][0]["paths"] = ["."]
        self.write(".github/ci-images.json", json.dumps(cfg))
        self.base = self.commit()
        self.write(".github/workflows/pr-main-timing.yml")
        self.assertEqual(self.plan()["exclusion"], "")
