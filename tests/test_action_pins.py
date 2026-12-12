import re
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
ACTION_REF = re.compile(r'^\s*-?\s*uses:\s+[\w.-]+/[\w./-]+@([^\s#]+)', re.MULTILINE)


class ActionPinTest(unittest.TestCase):
    def test_external_uses_have_full_commit_pins(self):
        for tree in (ROOT / ".github", ROOT / "templates"):
            for path in tree.rglob("*.yml"):
                for ref in ACTION_REF.findall(path.read_text()):
                    with self.subTest(path=path.relative_to(ROOT), ref=ref):
                        self.assertRegex(ref, r"^[0-9a-f]{40}$")

    def test_selective_delivery_example_composes_with_base(self):
        import shutil
        import subprocess
        import tempfile
        block = (ROOT / 'README.md').read_text().split('<!-- selective-delivery -->')[1].split('```yaml\n')[1].split('```')[0]
        with tempfile.TemporaryDirectory() as directory:
            for layer in ('base', 'npm', 'production-bundle'):
                shutil.copytree(ROOT / 'templates' / layer, directory, dirs_exist_ok=True)
            workflow = Path(directory) / '.github/workflows/ci.yml'
            with workflow.open('a') as file:
                file.write('\n' + block)
            subprocess.run(['git', 'init', '-q'], cwd=directory, check=True)
            subprocess.run(['actionlint'], cwd=directory, check=True)
