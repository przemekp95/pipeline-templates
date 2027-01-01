import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

from workflow_yaml import workflow


BASE = Path(__file__).resolve().parents[1] / 'templates/base/.github'
HELPER = BASE / 'scripts/reuse-pr-checks.py'


class WorkflowTest(unittest.TestCase):
    def test_only_opted_in_pushes_can_reuse_and_always_classify(self):
        verify = workflow(BASE / 'workflows/ci.yml')["jobs"]['verify']
        steps = verify['steps']
        by_id = {step['id']: step for step in steps if 'id' in step}
        self.assertEqual(by_id['compare']['if'], "github.event_name == 'pull_request' && vars.CI_REUSE_PR_CHECKS == 'true'")
        self.assertEqual(by_id['reuse']['if'], "github.event_name == 'push' && vars.CI_REUSE_PR_CHECKS == 'true'")
        self.assertEqual(by_id['impact']['uses'], './.github/actions/classify-impact')
        self.assertNotIn('if', by_id['impact'])
        for key in ('documentation', 'images'):
            self.assertEqual(verify['outputs'][key], '${{ steps.impact.outputs.' + key + ' }}')
        setup = next(step for step in steps if step.get('uses') == './.github/actions/setup-project')
        check = next(step for step in steps if step.get('name') == 'Run full project verification')
        self.assertEqual(check['run'].strip(), './.codex/verify')
        self.assertEqual([step for step in steps if step.get('if') == "steps.reuse.outputs.confirmed != 'true'"],
                         [setup, check])
        proof_name = 'Checked PR ${{ github.event.pull_request.number }} base ${{ github.event.pull_request.base.sha }}'
        proof = next(step for step in steps if step.get('name') == proof_name)
        self.assertEqual(proof['if'], "github.event_name == 'pull_request' && steps.compare.outputs.match == 'true'")


spec = importlib.util.spec_from_file_location('reuse', HELPER)
reuse = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reuse)


class ProofTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.git('init', '--quiet')
        empty = self.git('write-tree')
        self.base = self.git('commit-tree', empty, '-m', 'base')
        Path(self.temp.name, 'updated').write_text('updated')
        self.git('add', 'updated')
        self.tree = self.git('write-tree')
        self.head = self.git('commit-tree', self.tree, '-p', self.base, '-m', 'branch')
        self.merge = self.git('commit-tree', self.tree, '-p', self.base, '-p', self.head, '-m', 'merge')
        self.squash = self.git('commit-tree', self.tree, '-p', self.base, '-m', 'main')
        self.git('update-ref', 'HEAD', self.squash)
        self.env = dict(GITHUB_REPOSITORY='owner/repo', GITHUB_EVENT_NAME='push', GITHUB_RUN_ATTEMPT='1',
                        GITHUB_REF='refs/heads/main', GITHUB_SHA=self.squash, BASE_SHA=self.base,
                        CI_REUSE_PR_CHECKS='true')
        repo = dict(full_name='owner/repo')
        self.pull = dict(number=4, merge_commit_sha=self.squash, created_at='2026-01-15T12:00:00Z',
                         merged_at='2026-01-15T12:05:00Z',
                         base=dict(sha=self.base, ref='main', repo=repo),
                         head=dict(sha=self.head, ref='feature', repo=repo))
        ok = dict(status='completed', conclusion='success')
        self.run = dict(**ok, id=35, path='.github/workflows/ci.yml', event='pull_request',
                        run_attempt=1, head_sha=self.head, head_branch='feature',
                        head_commit=dict(tree_id=self.tree, id=self.head), repository=repo,
                        head_repository=repo, created_at='2026-01-15T12:00:01Z',
                        updated_at='2026-01-15T12:03:00Z')
        self.job = dict(**ok, name='verify', run_id=35, run_attempt=1, head_sha=self.head,
                        steps=[dict(**ok, name=f'Checked PR 4 base {self.base}'),
                               dict(**ok, name='Run full project verification')])
        self.responses = {
            f'commits/{self.squash}/pulls?per_page=100': [self.pull],
            f'actions/runs?event=pull_request&head_sha={self.head}&per_page=100':
                dict(total_count=1, workflow_runs=[self.run]),
            'actions/runs/35/attempts/1/jobs?per_page=100': dict(total_count=1, jobs=[self.job]),
        }

    def git(self, *args):
        return subprocess.check_output(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.com', *args],
                                       cwd=self.temp.name, text=True).strip()

    def test_pr_proof_requires_checked_merge_both_parents_and_same_tree(self):
        env = dict(self.env, GITHUB_EVENT_NAME='pull_request', GITHUB_SHA=self.merge, HEAD_SHA=self.head)
        self.git('update-ref', 'HEAD', self.merge)
        self.assertTrue(reuse.decide(env, self.git, self.fail))
        for changed in [dict(HEAD_SHA=self.base), dict(BASE_SHA=self.head), dict(GITHUB_SHA=self.head)]:
            self.assertFalse(reuse.decide(env | changed, self.git, self.fail))
        other = self.git('commit-tree', self.git('rev-parse', self.base + '^{tree}'),
                         '-p', self.base, '-p', self.head, '-m', 'different')
        self.git('update-ref', 'HEAD', other)
        self.assertFalse(reuse.decide(env | dict(GITHUB_SHA=other), self.git, self.fail))

    def test_matching_opted_in_push_only(self):
        self.assertTrue(reuse.decide(self.env, self.git, self.responses.__getitem__))
        for changes in [dict(CI_REUSE_PR_CHECKS=''), dict(GITHUB_RUN_ATTEMPT='2'), dict(BASE_SHA=self.head),
                        dict(GITHUB_SHA=self.merge), dict(GITHUB_REF='refs/heads/test')]:
            self.assertFalse(reuse.decide(self.env | changes, self.git, self.responses.__getitem__))
        def offline(_):
            raise subprocess.TimeoutExpired('gh', 5)
        self.assertFalse(reuse.decide(self.env, self.git, offline))

    def test_ambiguous_stale_or_failed_evidence_never_allows_reuse(self):
        for obj, key, wrong in [
            (self.pull, 'merged_at', None), (self.pull, 'merge_commit_sha', self.head),
            (self.pull['head'], 'repo', dict(full_name='fork/repo')), (self.pull['base'], 'sha', self.head),
            (self.run, 'run_attempt', 2), (self.run, 'conclusion', 'failure'),
            (self.run, 'event', 'push'), (self.run, 'updated_at', '2026-01-15T12:06:00Z'),
            (self.run['head_commit'], 'tree_id', self.head), (self.run, 'head_sha', self.base),
            (self.job, 'head_sha', self.base), (self.job, 'conclusion', 'skipped'),
            (self.job['steps'][0], 'name', 'Checked PR 4 base wrong'),
            (self.job['steps'][1], 'conclusion', 'skipped'),
            (self.job, 'steps', []), (self.responses['actions/runs/35/attempts/1/jobs?per_page=100'], 'total_count', 101),
        ]:
            with self.subTest(key=key):
                original = obj[key]
                obj[key] = wrong
                self.assertFalse(reuse.decide(self.env, self.git, self.responses.__getitem__))
                obj[key] = original
        self.responses[f'commits/{self.squash}/pulls?per_page=100'].append(self.pull)
        self.assertFalse(reuse.decide(self.env, self.git, self.responses.__getitem__))
