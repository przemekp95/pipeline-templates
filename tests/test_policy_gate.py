import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


GATE = Path(__file__).parents[1] / ".codex" / "hooks" / "policy_gate.py"


class PolicyGateTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.repo = Path(self.tempdir.name)
        self.run_command("git", "init", "-q")
        self.run_command("git", "config", "user.email", "gate@example.invalid")
        self.run_command("git", "config", "user.name", "Policy Gate Test")
        (self.repo / "tracked.txt").write_text("initial\n", encoding="utf-8")
        self.run_command("git", "add", "tracked.txt")
        self.run_command("git", "commit", "-qm", "initial")
        (self.repo / ".codex").mkdir()

    def tearDown(self):
        self.tempdir.cleanup()

    def run_command(self, *args):
        return subprocess.run(
            args,
            cwd=self.repo,
            check=True,
            text=True,
            capture_output=True,
        )

    def write_verifier(self, body):
        verifier = self.repo / ".codex" / "verify"
        verifier.write_text("#!/bin/sh\nset -eu\n" + body, encoding="utf-8")
        verifier.chmod(0o755)

    def run_gate(self, *, stop_hook_active=False, cwd=None):
        payload = {
            "cwd": str(cwd or self.repo),
            "hook_event_name": "Stop",
            "stop_hook_active": stop_hook_active,
            "turn_id": "turn-test",
        }
        return subprocess.run(
            [sys.executable, str(GATE)],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            check=False,
        )

    def test_success_is_cached_for_unchanged_worktree(self):
        self.write_verifier(
            'count=.git/verify-count\n'
            'n=0\n'
            '[ ! -f "$count" ] || n=$(cat "$count")\n'
            'n=$((n + 1))\n'
            'printf "%s" "$n" > "$count"\n'
        )
        (self.repo / "tracked.txt").write_text("changed\n", encoding="utf-8")

        first = self.run_gate()
        second = self.run_gate()

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, "")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(second.stdout, "")
        self.assertEqual((self.repo / ".git" / "verify-count").read_text(), "1")

    def test_failure_blocks_and_reports_tail(self):
        self.write_verifier('printf "policy failure marker\\n" >&2\nexit 7\n')
        (self.repo / "tracked.txt").write_text("changed\n", encoding="utf-8")

        result = self.run_gate()

        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["decision"], "block")
        self.assertIn("policy failure marker", output["reason"])
        self.assertIn("exit 7", output["reason"])

    def test_repeated_unchanged_failure_stops_without_looping(self):
        self.write_verifier("exit 9\n")
        (self.repo / "tracked.txt").write_text("changed\n", encoding="utf-8")
        first = self.run_gate()

        second = self.run_gate(stop_hook_active=True)

        self.assertEqual(json.loads(first.stdout)["decision"], "block")
        output = json.loads(second.stdout)
        self.assertFalse(output["continue"])
        self.assertIn("still failing", output["stopReason"])

    def test_missing_verifier_blocks_with_setup_message(self):
        result = self.run_gate()

        output = json.loads(result.stdout)
        self.assertEqual(output["decision"], "block")
        self.assertIn(".codex/verify", output["reason"])

    def test_non_repository_directory_is_ignored(self):
        with tempfile.TemporaryDirectory() as outside_tempdir:
            result = self.run_gate(cwd=Path(outside_tempdir))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
