import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "templates/production-bundle/.ci/promote-release.sh"
REVISION = "a" * 40
IMAGE = "ghcr.io/example/app@sha256:" + "b" * 64


class PromotionTest(unittest.TestCase):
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
