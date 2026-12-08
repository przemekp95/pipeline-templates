const targetSeconds = 600;

function duration(seconds) {
  return `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`;
}

module.exports = async function reportPrMain({ github, context, core, productionJobs = [] }) {
  const run = context.payload.workflow_run;
  const { owner, repo } = context.repo;
  const repository = `${owner}/${repo}`.toLowerCase();
  const pulls = await github.paginate('GET /repos/{owner}/{repo}/commits/{commit_sha}/pulls', {
    owner, repo, commit_sha: run.head_sha,
  });
  const matches = pulls.filter(pull =>
    pull.merged_at && pull.merge_commit_sha === run.head_sha &&
    pull.base.ref === run.head_branch && pull.base.repo.full_name.toLowerCase() === repository
  );
  if (matches.length !== 1) {
    await core.summary.addRaw('No matching merged PR could be uniquely identified for this commit.').write();
    return;
  }

  const [pull] = matches;
  if (run.conclusion !== 'success' && !productionJobs.length) {
    const message = `PR #${pull.number} has not reached green (${run.conclusion}).`;
    core.warning(message);
    await core.summary.addRaw(message).write();
    return;
  }

  const jobs = await github.paginate('GET /repos/{owner}/{repo}/actions/runs/{run_id}/attempts/{attempt_number}/jobs', {
    owner, repo, run_id: run.id, attempt_number: run.run_attempt,
  });
  const active = jobs.filter(job => job.conclusion !== 'skipped');
  const ci = active.filter(job => !productionJobs.includes(job.name));
  const production = active.filter(job => productionJobs.includes(job.name));
  const completeAt = checks => checks.length && checks.every(job => job.conclusion === 'success')
    ? Math.max(...checks.map(job => Date.parse(job.completed_at)))
    : NaN;
  const ciAt = completeAt(ci);
  const productionAt = completeAt(production);
  const finishedAt = productionJobs.length ? Math.max(ciAt, productionAt) : ciAt;
  const startedAt = Date.parse(pull.created_at);
  const mergedAt = Date.parse(pull.merged_at);
  if (productionJobs.length && (run.conclusion !== 'success' || !Number.isFinite(finishedAt))) {
    const ciResult = Number.isFinite(ciAt) && ciAt >= mergedAt && mergedAt >= startedAt
      ? duration((ciAt - startedAt) / 1000)
      : 'not green';
    const message = `PR #${pull.number}: Production unavailable or unverified (${run.conclusion}).`;
    core.warning(message);
    await core.summary.addRaw(`${message}\n\nCI before production: ${ciResult}.`).write();
    return;
  }
  if (!(startedAt <= mergedAt && mergedAt <= finishedAt) || !Number.isFinite(finishedAt)) {
    const message = `PR #${pull.number} has incomplete or inconsistent timing data.`;
    core.warning(message);
    await core.summary.addRaw(message).write();
    return;
  }

  const untilMerge = (mergedAt - startedAt) / 1000;
  const afterMerge = (finishedAt - mergedAt) / 1000;
  const total = untilMerge + afterMerge;
  const result = total <= targetSeconds ? 'Within goal' : 'Over goal';
  if (total > targetSeconds) {
    core.warning(`PR #${pull.number} took ${duration(total)} to reach green, above the 10-minute goal.`);
  }

  await core.summary.addRaw([
    `## PR #${pull.number} to green on \`${run.head_branch}\``,
    '',
    '| Phase | Duration |',
    '| --- | ---: |',
    `| PR opened → merge | ${duration(untilMerge)} |`,
    ...(productionJobs.length ? [
      `| PR opened → CI before production | ${duration((ciAt - startedAt) / 1000)} |`,
      `| PR opened → Verified production | ${duration((productionAt - startedAt) / 1000)} |`,
      `| Merge → verified delivery | ${duration(afterMerge)} |`,
    ] : [`| Merge → green | ${duration(afterMerge)} |`]),
    `| Total | ${duration(total)} |`,
    '',
    `**${result}** · Goal: 10m 00s · CI attempt: ${run.run_attempt}`,
  ].join('\n')).write();
};
