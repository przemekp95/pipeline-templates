const assert = require('node:assert/strict');
const test = require('node:test');
const report = require('../templates/base/.github/scripts/report-pr-main.cjs');

const repo = { owner: 'example', repo: 'project' };
const sha = 'a'.repeat(40);
const run = { id: 101, run_attempt: 2, head_sha: sha, head_branch: 'main', conclusion: 'success' };
const pull = {
  number: 7,
  created_at: '2026-12-08T12:00:00Z',
  merged_at: '2026-12-08T12:07:00Z',
  merge_commit_sha: sha,
  base: { ref: 'main', repo: { full_name: 'example/project' } },
};

async function execute({ pulls = [pull], finishedAt = '2026-12-08T12:10:00Z', conclusion = 'success', productionJobs = [], jobs } = {}) {
  const summaries = [];
  const warnings = [];
  const github = {
    async paginate(endpoint, params) {
      if (endpoint.startsWith('GET /repos/{owner}/{repo}/commits/')) {
        assert.deepEqual(params, { ...repo, commit_sha: sha });
        return pulls;
      }
      assert.equal(endpoint, 'GET /repos/{owner}/{repo}/actions/runs/{run_id}/attempts/{attempt_number}/jobs');
      assert.deepEqual(params, { ...repo, run_id: 101, attempt_number: 2 });
      return jobs ?? [
        { conclusion: 'success', completed_at: finishedAt },
        { conclusion: 'success', completed_at: '2026-12-08T12:08:00Z' },
        { conclusion: 'skipped', completed_at: '2026-12-08T12:15:00Z' },
      ];
    },
  };
  const core = {
    summary: { addRaw(text) { summaries.push(text); return this; }, async write() {} },
    warning: message => warnings.push(message),
  };
  await report({ github, core, productionJobs, context: { repo, payload: { workflow_run: { ...run, conclusion } } } });
  return { summary: summaries.join('\n'), warnings };
}

test('measures both phases, counts ten minutes as within goal and uses the last completed job', async () => {
  const { summary, warnings } = await execute();
  assert.match(summary, /#7/);
  assert.match(summary, /7m 00s/);
  assert.match(summary, /3m 00s/);
  assert.match(summary, /10m 00s/);
  assert.deepEqual(warnings, []);
});

test('reports a breach at ten minutes and one second', async () => {
  const { summary, warnings } = await execute({ finishedAt: '2026-12-08T12:10:01Z' });
  assert.match(summary, /10m 01s/);
  assert.equal(warnings.length, 1);
});

test('skips commits without an exact merged PR on the same base', async () => {
  const { summary, warnings } = await execute({
    pulls: [{ ...pull, merge_commit_sha: 'b'.repeat(40) }, { ...pull, merged_at: null }],
  });
  assert.match(summary, /No matching merged PR/);
  assert.deepEqual(warnings, []);
});

test('reports unsuccessful main CI without counting it as green', async () => {
  const { summary, warnings } = await execute({ conclusion: 'failure' });
  assert.match(summary, /has not reached green \(failure\)/);
  assert.equal(warnings.length, 1);
});

test('uses the verified production endpoint as the delivery deadline when configured', async () => {
  const { summary, warnings } = await execute({
    productionJobs: ['production / deploy'],
    jobs: [
      { name: 'verify', conclusion: 'success', completed_at: '2026-12-08T12:09:00Z' },
      { name: 'production / deploy', conclusion: 'success', completed_at: '2026-12-08T12:10:01Z' },
    ],
  });
  assert.match(summary, /CI before production.*9m 00s/);
  assert.match(summary, /Verified production.*10m 01s/);
  assert.equal(warnings.length, 1);
});

test('flags skipped production instead of claiming deployed', async () => {
  const { summary, warnings } = await execute({
    productionJobs: ['production / deploy'],
    jobs: [
      { name: 'verify', conclusion: 'success', completed_at: '2026-12-08T12:09:00Z' },
      { name: 'production / deploy', conclusion: 'skipped', completed_at: '2026-12-08T12:09:00Z' },
    ],
  });
  assert.match(summary, /Production unavailable/);
  assert.equal(warnings.length, 1);
});
