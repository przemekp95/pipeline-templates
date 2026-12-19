# Versioned GitHub Actions and workflows

Use one public catalog after owner approval. A private catalog would exclude public callers. A second distribution repository would require synchronization and another release history. Preserve Git history and publish only generic code going forward.

Use reusable workflows for PR timing and CI configuration checks. Keep repository-specific timing policy, tests, deployment targets, approvals and secrets in each caller. Composite actions handle shared verification steps. Use read-only permissions, immutable commit pins and a version tag. No automatic merge of dependency changes.

Enable GitHub Actions updates through Dependabot on each active consumer, retaining existing settings and integration branches. Start with a canary, validate the published references, then roll out via tested pull requests. Preserve existing required job names and release safeguards. Revert caller pins to roll back. Never move released tags.
