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
