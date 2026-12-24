import os
import unittest
from unittest.mock import patch

import test_kvm_pr as pr


class Services(unittest.TestCase):
    receipt = pr.PullRequestGate.receipt

    def load(self, group):
        workflow = pr.WORKFLOW.with_name('kvm-services.yml')
        with patch.object(pr, 'WORKFLOW', workflow), patch.dict(os.environ, KVM_GROUP=group):
            pr.PullRequestGate.setUp(self)

    check = pr.PullRequestGate.check_gate

    def test_images(self):
        self.load('images')
        fallback = dict.fromkeys(('dockerweb', 'dockereditorial', 'dockerqes'), 'hosted')
        published = self.receipt('dockerweb')
        pending = self.receipt('dockerqes', 'pending')
        pending.update(state='success', description='running:'+pending['description'])
        self.check([[published, pending]], fallback | dict(dockerweb='success'))
        self.check([[self.receipt('dockerweb','failure')]], fallback | dict(dockerweb='failure'))
        self.check([[self.receipt('postgres','pending'), published | dict(state='failure')]], fallback)
        self.env['KVM_TRIGGERING_ACTOR'] = 'another'
        self.check([], fallback)

    def test_e2e(self):
        self.load('e2e')
        tasks = ('postgres','redis','corebrowser1','corebrowser2','suppbrowser1','suppbrowser2','suppbrowser3')
        hosted = self.receipt('redis','error')
        hosted.update(state='success', description='hosted:'+hosted['description'])
        self.check([[hosted, *map(self.receipt, tasks)]], dict.fromkeys(tasks,'success') | dict(redis='hosted'))
        self.check([[]], dict.fromkeys(tasks,'hosted'))

    def test_signed_failure_wins_within_snapshot(self):
        self.load('images')
        failed = self.receipt('dockerweb', 'failure')
        others = [self.receipt('dockereditorial'), self.receipt('dockerqes')]
        expected = dict(dockerweb='failure', dockereditorial='success', dockerqes='success')
        for state in ('success', 'pending', 'error'):
            with self.subTest(state=state):
                newer = self.receipt('dockerweb', state)
                self.check([[newer, *others, failed]], expected)
        success = self.receipt('dockerweb')
        forged = success | dict(state='failure')
        self.check([[success, *others, forged]], expected | dict(dockerweb='success'))
