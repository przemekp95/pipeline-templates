"""Use read-only GitHub job metadata, never a PR-supplied artifact."""
from datetime import datetime
import json
import os
import re
import subprocess


def passed(item):
    return item['status'] == 'completed' and item['conclusion'] == 'success'


def page(data, field):
    rows = data[field]
    if len(rows) != data['total_count']:
        raise ValueError('Partial response')
    return rows


def pushed_tree_verified(api, repo, sha, base, tree):
    pr, = api(f'commits/{sha}/pulls?per_page=100')
    head = pr['head']['sha']
    if not (pr['base']['repo']['full_name'] == pr['head']['repo']['full_name'] == repo
            and pr['base']['ref'] == 'main' and pr['base']['sha'] == base
            and pr['merge_commit_sha'] == sha and pr['merged_at']
            and re.fullmatch('[a-f0-9]{40}', head)):
        return False

    # Ambiguous runs and partial reruns are ineligible, even if a past run passed.
    runs = page(api(f'actions/runs?event=pull_request&head_sha={head}&per_page=100'), 'workflow_runs')
    run, = [item for item in runs if item['path'] == '.github/workflows/ci.yml']
    if not (passed(run) and run['run_attempt'] == 1 and run['event'] == 'pull_request'
            and run['head_repository']['full_name'] == run['repository']['full_name'] == repo
            and run['head_branch'] == pr['head']['ref'] and run['head_sha'] == run['head_commit']['id'] == head
            and run['head_commit']['tree_id'] == tree
            and datetime.fromisoformat(pr['created_at']) <= datetime.fromisoformat(run['created_at'])
            <= datetime.fromisoformat(run['updated_at']) <= datetime.fromisoformat(pr['merged_at'])):
        return False

    jobs = page(api(f"actions/runs/{run['id']}/attempts/1/jobs?per_page=100"), 'jobs')
    job, = [item for item in jobs if item['name'] == 'verify']
    required = {f"Checked PR {pr['number']} base {base}", 'Run full project verification'}
    return (passed(job) and job['run_id'] == run['id'] and job['run_attempt'] == 1
            and job['head_sha'] == head and required <= {s['name'] for s in job['steps'] if passed(s)})


def decide(env, git, api):
    try:
        sha, base = env['GITHUB_SHA'], env['BASE_SHA']
        if env['GITHUB_RUN_ATTEMPT'] != '1' or git('rev-parse', 'HEAD') != sha:
            return False
        parents = git('show', '-s', '--format=%P', 'HEAD').split()
        tree = git('rev-parse', 'HEAD^{tree}')
        if env['GITHUB_EVENT_NAME'] == 'pull_request':
            return parents == [base, env['HEAD_SHA']] and tree == git('rev-parse', 'HEAD^2^{tree}')
        if (env['GITHUB_EVENT_NAME'] != 'push' or env['GITHUB_REF'] != 'refs/heads/main'
                or env.get('CI_REUSE_PR_CHECKS') != 'true' or not parents or parents[0] != base):
            return False
        return pushed_tree_verified(api, env['GITHUB_REPOSITORY'], sha, base, tree)
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
        return False


def command(*args):
    return subprocess.check_output(args, timeout=15, text=True, stderr=subprocess.PIPE).strip()


if __name__ == '__main__':
    def api(path):
        return json.loads(command('gh', 'api', f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"))

    result = decide(os.environ, lambda *args: command('git', *args), api)
    key = 'match' if os.environ['GITHUB_EVENT_NAME'] == 'pull_request' else 'confirmed'
    print(f'PR verification evidence: {key}={result}')
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
        print(f'{key}={str(result).lower()}', file=output)
