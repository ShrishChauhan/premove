# Merge a PR

Do this after the other account approves the branch diff. The script refuses to merge unless every CI check passes.

## Rules

- Name a PR by its branch in every command. `gh` accepts a branch name wherever it accepts a number.
- Read PR numbers from `gh` output or `HANDOFF.md`. Never predict them. Dependabot and fix PRs take numbers too.
- Never stack PRs. When a task splits, each PR branches from main after the previous one merges. Deleting a merged branch closes every PR stacked on it.
- Dependabot PRs: list them with `gh pr list --author app/dependabot` before merging. Dependabot closes and replaces its own PRs, so old numbers go stale.

## Steps

1. Run the script with the branch name from `HANDOFF.md`:

   ```
   powershell -ExecutionPolicy Bypass -File tools/merge-pr.ps1 feat/<task>
   ```

2. The script refuses when the folder has a branch other than main or the merged branch checked out. That means a session is working here. Wait for its handoff.
3. The script waits for CI. A failed check stops it before the merge. Send the output to the other account.
4. On success it squashes, deletes the branch, switches to main and pulls.

## Check

The last line shows the squash commit on main, with the PR number in brackets.
