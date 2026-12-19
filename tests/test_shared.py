import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "actions/ci-policy/check.rb"
CONFIG = "version: 2\nupdates:\n  - package-ecosystem: github-actions\n    directory: /\n    schedule: {interval: weekly}\n"
PIN = "przemekp95/pipeline-templates/.github/workflows/ci-policy.yml@" + "a"*40


class SharedPolicy(unittest.TestCase):
    def check(self, config=CONFIG, ref=PIN, extra=""):
        with tempfile.TemporaryDirectory() as root:
            github = Path(root) / ".github"
            (github / "workflows").mkdir(parents=True)
            (github / "dependabot.yml").write_text(config)
            (github / "workflows/ci.yml").write_text(
                f"jobs:\n  policy:\n    uses: {ref} # v1.0.0\n{extra}")
            return subprocess.run(["ruby", SCRIPT], cwd=root, capture_output=True).returncode

    def test_valid(self):
        self.assertEqual(self.check(), 0)
        self.assertEqual(self.check(CONFIG.replace("weekly", "daily")), 0)

    def test_bad_coverage(self):
        for config in ("", CONFIG.replace("github-actions", "npm"),
                       CONFIG.replace("directory: /", "directory: /sub"),
                       CONFIG+"    open-pull-requests-limit: 0\n", CONFIG+"updates: []\n"):
            self.assertNotEqual(self.check(config), 0)

    def test_unpinned(self):
        self.assertNotEqual(self.check(ref=PIN.split("@")[0]+"@main"), 0)
        self.assertNotEqual(self.check(extra="  policy: {}\n"), 0)
