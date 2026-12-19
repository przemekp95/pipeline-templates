# Shared CI rollout

1. Test missing and valid Dependabot coverage, duplicate keys, mutable catalog pins, read-only checks and tag comments via tests/test_shared.py. Reject malformed files without running repository scripts.
2. Add actions/ci-policy and actions/pr-timing. Exercise both entry points in catalog CI. Keep timing rules in trusted default branch scripts. Tag the verified action sources.
3. Add workflow_call wrappers in .github/workflows pinned to the tested action sources. Test with actionlint and ./.codex/verify. Record a stable release.
4. Pin callers by full commit in .github/workflows/shared-ci.yml and adapt compatible timing jobs. Preserve existing updates. Pilot on one private repository before broad integration.
5. Verify GitHub checks and release status. Restore previous caller files via revert if a migration fails.
