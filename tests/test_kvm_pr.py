import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

WORKFLOW = Path(__file__).resolve().parents[1] / '.github/workflows/kvm-pr.yml'
COVERAGE = ('web1','web2','web3','core1','core2','core3')
RECEIPT = 'a'*40 + ':' + 'b'*64
HOSTED = dict.fromkeys(('lint', 'routing1', 'routing2', 'editorial') + COVERAGE, 'hosted')
DONE = {k: RECEIPT if k in COVERAGE else 'success' for k in HOSTED}


class PullRequestGate(unittest.TestCase):
    def setUp(self):
        self.assertTrue(WORKFLOW.is_file(), 'missing PR workflow')
        code = textwrap.dedent(WORKFLOW.read_text().split("<<'PY'\n")[1]).rsplit('\nPY', 1)[0]
        self.gate = {'__name__': 'test'}
        exec(code, self.gate)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.key = Path(tmp.name)/'key'
        subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',self.key], check=True)
        owner = dict(login='owner', id=12, type='User')
        repo = dict(full_name='owner/project', private=True, owner=owner, id=22)
        self.pr = dict(number=7, draft=False, user=owner, head=dict(repo=repo, sha='a'*40),
                       base=dict(repo=repo, ref='main', sha='b'*40))
        self.event = dict(repository=repo, pull_request=self.pr, sender=owner)
        self.env = dict(GITHUB_REPOSITORY='owner/project', GITHUB_EVENT_NAME='pull_request',
                        GITHUB_SHA='c'*40, GITHUB_RUN_ID='80', GITHUB_RUN_ATTEMPT='2',
                        KVM_ACTOR='owner', KVM_ACTOR_ID='12', KVM_TRIGGERING_ACTOR='owner',
                        PUB=self.key.with_suffix('.pub').read_text().strip(), TOKEN='fake')

    def receipt(self, task='lint', state='success', age=0, suffix=None):
        issued = str(1800000000 - age)
        if task in COVERAGE and state == 'success':
            issued += ':' + RECEIPT if suffix is None else suffix
        msg = f"v2|owner/project|7|{'a'*40}|{'b'*40}|{'c'*40}|80|2|{task}|{state}|{issued}"
        signed = subprocess.run(['ssh-keygen','-q','-Y','sign','-f',self.key,'-n','kvm-pr'],
                                input=msg.encode(), capture_output=True, check=True)
        url = 'https://github.com/owner/project/actions/runs/80#'
        return dict(context='nucbox/'+task, state=state, description=issued,
                    target_url=url+base64.urlsafe_b64encode(signed.stdout).decode())

    def check_gate(self, pages, expected):
        clock = SimpleNamespace(time=lambda: 1800000000, monotonic=lambda: 0,
                                sleep=lambda _: self.fail('unexpected wait'))
        fetch = Mock(side_effect=pages)
        with patch.dict(self.gate, fetch=fetch, time=clock):
            self.assertEqual(self.gate['decide'](self.event, self.env), expected)
        self.assertEqual(fetch.call_count, len(pages))

    def test_latest_valid_per_task(self):
        done = [self.receipt(t) for t in HOSTED]
        self.check_gate([[self.receipt('lint','failure'),self.receipt('routing2','error'),*done]],
                        DONE | dict(lint='failure',routing2='hosted'))
        self.check_gate([[self.receipt(state='pending')]], HOSTED)

    def test_invalid_or_absent(self):
        bad = [self.receipt(age=1001), self.receipt(age=-60), self.receipt() | dict(state='failure'),
               self.receipt() | dict(target_url='bad'), self.receipt() | dict(context='nucbox/editorial')]
        self.check_gate([bad], HOSTED)
        self.env['GITHUB_RUN_ATTEMPT'] = '3'
        self.check_gate([[self.receipt()]], HOSTED)
        self.check_gate([None], HOSTED)

    def test_trust(self):
        for field in ('KVM_ACTOR','KVM_TRIGGERING_ACTOR','GITHUB_EVENT_NAME'):
            with patch.dict(self.env,{field:'stranger'}):
                self.check_gate([], HOSTED)
        for obj, change in [(self.pr,dict(draft=True)),(self.pr['base'],dict(ref='other')),
                            (self.pr['head'],dict(repo=dict(id=34,full_name='fork/project'))),
                            (self.event['repository'],dict(private=False)),
                            (self.pr,dict(user=dict(login='dependabot[bot]',id=123)))]:
            with patch.dict(obj,change):
                self.check_gate([], HOSTED)
        self.pr['user'] = dict(login='dependabot[bot]',id=49699333,type='Bot')
        self.check_gate([], HOSTED)
        self.event['sender'] = self.pr['user']
        self.env.update(KVM_ACTOR='dependabot[bot]', KVM_ACTOR_ID='49699333',
                        KVM_TRIGGERING_ACTOR='dependabot[bot]')
        self.check_gate([[self.receipt()]], HOSTED | dict(lint='success'))
        self.env['KVM_TRIGGERING_ACTOR'] = 'owner'
        self.check_gate([], HOSTED)

    def test_partial_snapshot(self):
        self.check_gate([[self.receipt(), self.receipt('routing1', 'pending')]],
                        HOSTED | dict(lint="success"))

    def test_signed_notifications(self):
        running = self.receipt(state='pending')
        running.update(state='success', description='running:'+running['description'])
        hosted = self.receipt(state='error')
        hosted.update(state='success', description='hosted:'+hosted['description'])
        rest = [self.receipt(t) for t in HOSTED if t != 'lint']
        self.check_gate([[running]], HOSTED)
        self.check_gate([[hosted, self.receipt(), *rest]], DONE | dict(lint='hosted'))
        self.check_gate([[running | dict(description=running['description'][8:])]], HOSTED)

    def test_precomputed_receipt(self):
        self.check_gate([[self.receipt(age=1000)]], HOSTED | dict(lint='success'))

    def test_signed_coverage(self):
        valid = self.receipt('core2')
        edited = valid | dict(description=valid['description'][:-1]+'c')
        self.check_gate([[edited, self.receipt('web1', suffix=''),
                          self.receipt('web2', suffix=':xxx'), self.receipt('web3', 'failure'),
                          self.receipt('core3')]], HOSTED | dict(web3='failure', core3=RECEIPT))

    def test_failure_wins_and_outage_falls_back(self):
        failed = self.receipt('web1','failure')
        self.check_gate([[self.receipt('web1'), failed]], HOSTED | dict(web1='failure'))
        self.check_gate([[failed, None]], HOSTED | dict(web1='failure'))
        for outage in (None, OSError(), TimeoutError(), [None]):
            self.check_gate([outage], HOSTED)
