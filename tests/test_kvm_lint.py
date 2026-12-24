import base64
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

WORKFLOW = Path(__file__).resolve().parents[1] / '.github/workflows/kvm-lint.yml'


class Receipts(unittest.TestCase):
    def test_receipts(self):
        self.assertTrue(WORKFLOW.is_file(), 'missing reusable workflow')
        source = WORKFLOW.read_text().split('        run: |\n', 1)[1].split('\n      - ', 1)[0]
        script = '\n'.join(line[10:] for line in source.splitlines())
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / 'key'
            subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',key], check=True)
            env = dict(PATH=os.environ['PATH'], REPO='owner/project', REF='refs/heads/main',
                       SHA='a'*40, PUB=key.with_suffix('.pub').read_text().strip(),
                       GITHUB_OUTPUT=str(key.parent/'out'))

            def check(expected, result='success', age=0, **changes):
                issued = str(int(time.time()) - age)
                msg = f"v1|owner/project|refs/heads/main|{'a'*40}|{issued}|{result}"
                signed = subprocess.run(['ssh-keygen','-q','-Y','sign','-f',key,'-n','kvm-lint'],
                                        input=msg.encode(), capture_output=True, check=True)
                values = dict(env, ISSUED=issued, RESULT=result,
                              SIG=base64.b64encode(signed.stdout).decode())
                out = Path(env['GITHUB_OUTPUT'])
                out.write_text('')
                subprocess.run(['bash','-eo','pipefail','-c',script],env=values | changes,check=True)
                self.assertEqual(out.read_text(), 'route='+expected+'\n', changes)
            check('success')
            check('failure', 'failure')
            check('hosted', 'failure', RESULT='success')
            other = key.parent / 'other'
            subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',other], check=True)
            check('hosted', PUB=other.with_suffix('.pub').read_text().strip())
            check('hosted', age=901)
            check('hosted', age=-60)
            for change in (dict(SHA='b'*40), dict(REPO='other/project'), dict(SIG=''),
                           dict(REF='refs/heads/other'), dict(PUB=''), dict(SIG='!!!'),
                           dict(RESULT='failure'), dict(ISSUED='$(false)')):
                check('hosted', **change)
