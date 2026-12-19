import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "templates/production-bundle/.ci/promote-release.sh"
REVISION = "a" * 40
IMAGE = "ghcr.io/example/app@sha256:" + "b" * 64


class PromotionFixture(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        (self.root / ".ci").mkdir()
        (self.root / "gh").write_text('#!/bin/sh\ncat current\n')
        (self.root / "gh").chmod(0o755)
        (self.root / "current").write_text(REVISION)
        (self.root / "expected").write_text(REVISION)
        (self.root / ".ci/stage-release.sh").write_text(
            'set -eu\ncp "$1" staged\nprintf "stage\\n" >> history\n'
            'if [ -n "${ADVANCE_AFTER_STAGE:-}" ]; then printf "%s" "$ADVANCE_AFTER_STAGE" > current; fi\n'
            'if [ -n "${MODIFY_MANIFEST:-}" ]; then printf "%s" "$MODIFY_MANIFEST" > "$1"; fi\n'
        )
        (self.root / ".ci/promote-staged-release.sh").write_text(
            'set -eu\ndiff -u staged "$1"\nprintf "promote\\n" >> history\n'
        )
        (self.root / ".ci/verify-release.sh").write_text(
            'set -eu\ntest "$1" = "$(cat expected)"\nprintf "verify\\n" >> history\n'
            'printf "%s\\n" "${SMOKE_REVISION:-$1}"\n'
        )

    def run_release(self, bundle=None, **extra):
        if bundle is None:
            bundle = {"revision": REVISION, "images": {"web": IMAGE, "worker": IMAGE}}
        env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                   GITHUB_SHA=REVISION, GITHUB_REPOSITORY="example/project",
                   DEFAULT_BRANCH="main", RELEASE_BUNDLE=json.dumps(bundle), **extra)
        return subprocess.run(["bash", str(SCRIPT)], cwd=self.root, env=env,
                              capture_output=True, text=True)

    def history(self):
        path = self.root / "history"
        return path.read_text().splitlines() if path.exists() else []

class PromotionTest(PromotionFixture):
    def test_promotes_the_same_bundle_staged_and_checks_production(self):
        result = self.run_release()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.history(), ["stage", "promote", "verify"])
        self.assertEqual(json.loads((self.root / "staged").read_text())["images"]["web"], IMAGE)

    def test_bad_revision_or_mutable_image_never_reaches_staging(self):
        for bundle in (
            {"revision": "c" * 40, "images": {"web": IMAGE}},
            {"revision": REVISION, "images": {"web": "ghcr.io/example/app:latest"}},
            {"revision": REVISION, "images": {}},
        ):
            result = self.run_release(bundle)
            self.assertIn("Invalid release bundle", result.stderr)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(self.history(), [])

    def test_new_main_after_staging_prevents_production_switch(self):
        result = self.run_release(ADVANCE_AFTER_STAGE="c" * 40)
        self.assertIn("default branch advanced", result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.history(), ["stage"])

    def test_modified_staging_manifest_never_reaches_production(self):
        result = self.run_release(MODIFY_MANIFEST='{"malformed": true}')
        self.assertIn("release bundle changed during staging", result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.history(), ["stage"])

    def test_wrong_live_revision_fails_release(self):
        result = self.run_release(SMOKE_REVISION="c" * 40)
        self.assertIn("Production did not report the expected revision", result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.history(), ["stage", "promote", "verify"])

class ComponentPromotionTest(PromotionFixture):
    # Keep the legacy promotion fixtures but run the component contract separately.
    def setUp(self):
        super().setUp()
        self.bundle = {
            "revision": REVISION,
            "images": {"web": IMAGE, "worker": IMAGE.replace("/app@", "/jobs@")},
            "revisions": {"web": REVISION, "worker": "c" * 40},
        }
        self.state = {
            name: {"image": image, "revision": self.bundle["revisions"][name],
                   "healthy": True, "configMatches": True, "serviceMatches": True}
            for name, image in self.bundle["images"].items()
        }
        for environment, script in [("staging", "stage-release"), ("production", "promote-staged-release")]:
            (self.root / (environment + ".json")).write_text(json.dumps(self.bundle))
            (self.root / ".ci" / (script + ".sh")).write_text(
                'set -eu\ncp "$1" ' + environment + '.manifest\n'
                'printf "' + environment + ' %s\\n" "$2" >> history\n'
                'if [ -n "${MUTATE:-}" ]; then echo changed > "$1"; fi\n'
            )
        (self.root / ".ci/verify-release.sh").write_text(
            'set -eu\ntest "$1" = "$(cat expected)"\ndiff "$3" "$2.manifest"\n'
            'echo "verify $2" >> history\ncat "$2.json"\n'
        )

    def inspector(self, stage, production):
        for name, report in [("staging", stage), ("production", production)]:
            (self.root / (name + ".state")).write_text(json.dumps(report))
        (self.root / ".ci/inspect-components.sh").write_text(
            'set -eu\ntest -f "$2"\ncat "$1.state"\n'
            'if [ -n "${ADVANCE:-}" ] && [ "$1" = production ]; then echo new > current; fi\n'
            'if [ -n "${FAIL:-}" ]; then exit 1; fi\n'
        )

    def test_isolation_stops_unrelated_worker_refresh(self):
        self.inspector(self.state, {"web":self.state["web"]})
        result = self.run_release(self.bundle, CI_ISOLATE_COMPONENTS="true")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.history(), ["staging []","verify staging"])

    def test_isolation_allows_selected_web_only(self):
        self.inspector({"worker":self.state["worker"]}, {"worker":self.state["worker"]})
        result = self.run_release(self.bundle, CI_ISOLATE_COMPONENTS="true")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.history(), ['staging ["web"]', "verify staging", 'production ["web"]', "verify production"])

    def test_selects_independently_per_environment_and_verifies_both(self):
        self.inspector(self.state, {**self.state, "worker": {**self.state["worker"], "configMatches": False}})
        result = self.run_release(self.bundle)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.history(), ['staging []', 'verify staging', 'production ["worker"]', 'verify production'])

    def test_full_deploy_when_inspection_unavailable_or_untrustworthy(self):
        for mode in ("absent", "failed", "invalid"):
            with self.subTest(mode=mode):
                (self.root / "history").unlink(missing_ok=True)
                if mode != "absent":
                    state = self.state if mode == "failed" else ["web"]
                    self.inspector(state, state)
                result = self.run_release(self.bundle, FAIL="1" if mode == "failed" else "")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.history(), ['staging ["web","worker"]', 'verify staging',
                                                  'production ["web","worker"]', 'verify production'])

    def test_uncertain_or_wrong_component_never_skipped(self):
        for field, value in [("revision", "d" * 40), ("image", "other"), ("healthy", 1),
                             ("configMatches", None), ("serviceMatches", False)]:
            with self.subTest(field=field):
                self.inspector({**self.state, "web": {**self.state["web"], field: value}}, self.state)
                result = self.run_release(self.bundle)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.history()[-4], 'staging ["web"]')

    def test_wrong_observed_component_aborts_on_each_environment(self):
        for environment in ["staging", "production"]:
            for key, wrong in [("images", IMAGE), ("revisions", REVISION)]:
                with self.subTest(environment=environment, key=key):
                    (self.root / "history").unlink(missing_ok=True)
                    path = self.root / (environment + ".json")
                    mismatch = {**self.bundle, key: {**self.bundle[key], "worker": wrong}}
                    path.write_text(json.dumps(mismatch))
                    result = self.run_release(self.bundle)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(self.history()[-1], "verify " + environment)
                    path.write_text(json.dumps(self.bundle))

    def test_bad_component_map_is_rejected_before_deploy(self):
        for revisions in [None, {}, {"web": REVISION}, {"web": REVISION, "worker": "latest"},
                          {**self.bundle["revisions"], "extra": REVISION}]:
            result = self.run_release({**self.bundle, "revisions": revisions})
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(self.history(), [])

    def test_rechecks_branch_after_inspection_and_protects_manifest(self):
        self.inspector(self.state, self.state)
        for option in ("ADVANCE", "MUTATE"):
            with self.subTest(option=option):
                (self.root / "current").write_text(REVISION)
                (self.root / "history").unlink(missing_ok=True)
                result = self.run_release(self.bundle, **{option: "1"})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("staging []", self.history())
                self.assertNotIn("production []", self.history())

    def test_prepare_runs_during_staging_and_failure_stops_promotion(self):
        (self.root / ".ci/prepare-smoke.sh").write_text(
            'touch ready; for i in {1..100}; do if test -f staging.manifest; then exit 7; fi; sleep .01; done; exit 8\n')
        stage = self.root / ".ci/stage-release.sh"
        stage.write_text('for i in {1..100}; do if test -f ready; then break; fi; sleep .01; done\n'
                         'test -f ready || exit 9\n' + stage.read_text())
        result = self.run_release(self.bundle)
        self.assertEqual(result.returncode, 7)
        self.assertTrue((self.root / "staging.manifest").exists())
        self.assertFalse((self.root / "production.manifest").exists())
