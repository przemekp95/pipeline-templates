import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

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
        issued = str(int(time.time()) - age)
        if task in COVERAGE and state == 'success':
            issued += ':' + RECEIPT if suffix is None else suffix
        msg = f"v2|owner/project|7|{'a'*40}|{'b'*40}|{'c'*40}|80|2|{task}|{state}|{issued}"
        signed = subprocess.run(['ssh-keygen','-q','-Y','sign','-f',self.key,'-n','kvm-pr'],
                                input=msg.encode(), capture_output=True, check=True)
        url = 'https://github.com/owner/project/actions/runs/80#'
        return dict(context='nucbox/'+task, state=state, description=issued,
                    target_url=url+base64.urlsafe_b64encode(signed.stdout).decode())

    def check_gate(self, pages, expected, seconds=0):
        now = [0]
        def sleep(delay):
            now[0] += delay
        def fetch(*args):
            if now[0] >= 270 or now[0] == seconds == 35:
                raise AssertionError('request after deadline')
            if not pages:
                raise AssertionError('unexpected fetch')
            if isinstance(pages[0], Exception):
                raise pages[0]
            return pages.pop(0) if len(pages)>1 else pages[0]
        clock = SimpleNamespace(sleep=sleep, monotonic=lambda: now[0], time=time.time)
        with patch.dict(self.gate, fetch=fetch, time=clock):
            actual = self.gate['decide'](self.event, self.env)
        self.assertEqual(expected, actual)
        self.assertEqual(seconds, now[0])

    def test_latest_valid_per_task(self):
        done = [self.receipt(t) for t in HOSTED]
        self.check_gate([[self.receipt('lint','failure'),self.receipt('routing2','error'),*done]],
                        DONE | dict(lint='failure',routing2='hosted'))
        self.check_gate([[self.receipt(state='pending')], done], DONE, 5)
        self.check_gate([[self.receipt(state='pending')]], HOSTED, 270)

    def test_invalid_or_absent(self):
        bad = [self.receipt(age=950), self.receipt(age=-60), self.receipt() | dict(state='failure'),
               self.receipt() | dict(target_url='bad'), self.receipt() | dict(context='nucbox/editorial')]
        self.check_gate([bad], HOSTED, 35)
        self.env['GITHUB_RUN_ATTEMPT'] = '3'
        self.check_gate([[self.receipt()]], HOSTED, 35)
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
        self.check_gate([[self.receipt()]], HOSTED | dict(lint='success'), 35)
        self.env['KVM_TRIGGERING_ACTOR'] = 'owner'
        self.check_gate([], HOSTED)

    def test_partial_timeout(self):
        self.check_gate([[self.receipt(), self.receipt('routing1', 'pending')]],
                        HOSTED | dict(lint="success"), 270)

    def test_signed_notifications(self):
        running = self.receipt(state='pending')
        running.update(state='success', description='running:'+running['description'])
        hosted = self.receipt(state='error')
        hosted.update(state='success', description='hosted:'+hosted['description'])
        rest = [self.receipt(t) for t in HOSTED if t != 'lint']
        self.check_gate([[running]], HOSTED, 270)
        self.check_gate([[hosted, self.receipt(), *rest]], DONE | dict(lint='hosted'))
        self.check_gate([[running | dict(description=running['description'][8:])]], HOSTED, 35)

    def test_slow_jobs_finish_before_deadline(self):
        running = self.receipt(state='pending')
        running.update(state='success', description='running:'+running['description'])
        complete = [self.receipt(task) for task in HOSTED]
        for seconds in (190, 205, 265):
            with self.subTest(seconds=seconds):
                pages = [[running]] * (seconds // 5) + [complete]
                self.check_gate(pages, DONE, seconds)

    def test_signed_coverage(self):
        valid = self.receipt('core2')
        edited = valid | dict(description=valid['description'][:-1]+'c')
        self.check_gate([[edited, self.receipt('web1', suffix=''),
                          self.receipt('web2', suffix=':xxx'), self.receipt('web3', 'failure'),
                          self.receipt('core3')]], HOSTED | dict(web3='failure', core3=RECEIPT), 35)

    def test_terminal_failure_survives_outage_and_missing_rows(self):
        failed = [self.receipt('web1','failure'), self.receipt('lint')]
        for outage in (None, OSError(), TimeoutError(), [None]):
            self.check_gate([failed, outage], HOSTED | dict(web1='failure'), 5)
        self.check_gate([failed, []], HOSTED | dict(web1='failure'), 35)
        self.check_gate([failed, [self.receipt(t) for t in HOSTED]], DONE | dict(web1='failure'), 5)
