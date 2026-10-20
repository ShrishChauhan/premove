---
status: accepted
date: 2026-10-21
decision-makers: Shrish
---

# Run CI jobs by changed paths, with a project script

## Context and problem statement

GitHub Free gives 2,000 CI minutes per month. Every push ran all six jobs, so a docs-only push cost as much as a code push. Third-party Actions also read the repository on every run.

## Considered options

1. Run every job on every push
2. `dorny/paths-filter` Action
3. A short bash script that reads `git diff --name-only` against `main`

## Decision outcome

Chosen option: "a project script", because it adds no third-party Action and anyone can test it on their own computer.

### Consequences

- Good: docs-only branches skip the code jobs. Main still runs every job.
- Every Action is pinned to a commit SHA. Dependabot updates the pins each month.
- Bad: a new top-level code folder needs a rule in `.github/scripts/ci-changes.sh`, or no code job runs for it.

## More information

- `.github/scripts/ci-changes.sh`
