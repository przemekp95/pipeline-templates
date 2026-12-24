import base64
from pathlib import Path
import subprocess
import tempfile
import textwrap
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class Nightly(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1]/'.github/workflows/kvm-nightly.yml'
        self.assertTrue(path.is_file(), 'missing nightly workflow')
        code = textwrap.dedent(path.read_text().split("<<'PY'\n")[1]).rsplit('\nPY', 1)[0]
        self.gate = {'__name__': 'test'}
        exec(code, self.gate)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.key = Path(tmp.name)/'key'
        subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',self.key], check=True)
        self.event = dict(repository=dict(full_name='owner/project', id=22, private=True))
        self.env = dict(GITHUB_REPOSITORY='owner/project', GITHUB_REPOSITORY_ID='22',
                        GITHUB_EVENT_NAME='schedule', GITHUB_REF='refs/heads/main',
                        GITHUB_SHA='c'*40, GITHUB_RUN_ID='80', GITHUB_RUN_ATTEMPT='2',
                        MODE='smoke', PUB=self.key.with_suffix('.pub').read_text().strip(), TOKEN='fake')

    def receipt(self, state='success', age=0):
        issued = str(1800000000 - age)
        event, mode = self.env['GITHUB_EVENT_NAME'], self.env['MODE']
        msg = f"v1|owner/project|{'c'*40}|80|2|{event}|{mode}|{state}|{issued}"
        signed = subprocess.run(['ssh-keygen','-q','-Y','sign','-f',self.key,'-n','kvm-nightly'],
                                input=msg.encode(), capture_output=True, check=True)
        url = 'https://github.com/owner/project/actions/runs/80#'
        label = {'pending':'running:', 'error':'hosted:'}.get(state, '')
        return dict(context='nucbox/nightly-'+mode, state='success' if label else state,
                    description=label+issued, target_url=url+base64.urlsafe_b64encode(signed.stdout).decode())

    def check(self, pages, expected):
        clock = SimpleNamespace(time=lambda: 1800000000, monotonic=lambda: 0,
                                sleep=lambda _: self.fail('unexpected wait'))
        fetch = Mock(side_effect=pages)
        with patch.dict(self.gate, fetch=fetch, time=clock):
            self.assertEqual(self.gate['decide'](self.event, self.env), expected)
        self.assertEqual(fetch.call_count, len(pages))

    def test_schedule(self):
        good = self.receipt(age=900)
        self.check([[good]], 'success')
        self.check([[good, self.receipt('failure')]], 'failure')
        self.check([[self.receipt('pending')]], 'hosted')
        self.check([[self.receipt(age=901)]], 'hosted')
        self.check([[self.receipt('error')]], 'hosted')
        for change in (dict(GITHUB_RUN_ATTEMPT='3'), dict(GITHUB_SHA='d'*40),
                       dict(GITHUB_EVENT_NAME='workflow_dispatch'), dict(MODE='full')):
            with patch.dict(self.env, **change):
                self.check([[good | dict(context='nucbox/nightly-'+self.env['MODE'])]], 'hosted')

    def test_manual(self):
        self.env.update(GITHUB_EVENT_NAME='workflow_dispatch', MODE='full')
        pending = self.receipt('pending')
        self.check([[pending]], 'hosted')
        self.check([[self.receipt('failure')]], 'failure')
        self.check([[self.receipt()]], 'success')
        self.check([[pending | dict(description='running:1799999999')]], 'hosted')

    def test_untrusted(self):
        for change in (dict(GITHUB_REPOSITORY_ID='23'), dict(GITHUB_REF='refs/heads/dev'),
                       dict(GITHUB_EVENT_NAME='push'), dict(MODE='other'), dict(PUB='')):
            with patch.dict(self.env, **change):
                self.check([], 'hosted')
        self.event['repository']['private'] = False
        self.check([], 'hosted')
