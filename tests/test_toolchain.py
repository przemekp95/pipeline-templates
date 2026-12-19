import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class Toolchain(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for file, value in [(".nvmrc", "26.15.1"), (".php-version", "8.5"),
                            (".composer-version", "2.10.1")]:
            (self.root / file).write_text(value + "\n")

    def check(self, manager, tool, version, ok=False, pin="1.2.3"):
        for name, output in dict(node="v26.15.1", npm="1.2.3", corepack="0.37.0",
                                 php="8.5.4", composer="Composer version 2.10.1").items():
            script = self.root / name
            if name == tool:
                output = version
            script.write_text(f'#!/bin/sh\nif [ "$1" = pnpm ]; then echo 1.2.3; else echo "{output}"; fi\n')
            script.chmod(0o755)
        (self.root / "package.json").write_text('{"packageManager":"' + manager + '@' + pin + '"}')
        result = subprocess.run([Path.cwd() / "templates/base/.codex/check-toolchain", manager],
                                cwd=self.root, env=dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}"),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        if not ok:
            self.assertIn(tool, result.stderr.lower())

    def test_pins(self):
        for manager in ("npm", "pnpm", "composer"):
            self.check(manager, "", "", ok=True)
        self.check("npm", "node", "v26.15.0")
        self.check("npm", "npm", "1.2.2")
        self.check("npm", "npm", "1.2.3", pin="^1.2.3")
        self.check("pnpm", "pnpm", "", pin="1.2.4")
        self.check("pnpm", "corepack", "0.35.0")
        self.check("composer", "php", "8.4.4")
        self.check("composer", "composer", "Composer version 2.10.0")
