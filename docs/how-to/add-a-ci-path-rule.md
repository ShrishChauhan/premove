# Add a CI path rule

CI runs a code job on a branch only when the branch changes files that the job checks. The rules live in `.github/scripts/ci-changes.sh`. See decision record 0009.

Add a rule when you add a top-level code folder or a config file that a job reads. Without a rule, no code job runs for that folder.

## Steps

1. Open `.github/scripts/ci-changes.sh`.
2. Add the path to the pattern of the job group that checks it. Example: a new folder `tools/web-only/` that the web job checks:

   ```bash
   web=$(matches '^(web/|packages/|tools/web-only/|package\.json$|package-lock\.json$|\.nvmrc$)')
   ```

3. Test the script on your computer in Git Bash or a Linux shell:

   ```
   printf 'tools/web-only/x.ts\n' | bash .github/scripts/ci-changes.sh
   ```

   Expected output: `python=false`, `ml=false`, `web=true`, `docker=true`, `chess_py=false`.

4. Update the "CI" section of `README.md` if the rule changes which jobs run.

## Rules that already apply

- Python changes also run the web jobs, because the client drift check reads the API schema.
- Web changes also run the docker job.
- `pyproject.toml`, `uv.lock` and `.python-version` run both the python and the ml job.
- `ml/pyproject.toml` and `packages/chess-core-py/pyproject.toml` also run the docker job, because both images copy them.
- `packages/chess-core-py/`, `packages/chess-core/fixtures/` and the Python lock files run the `chess-core-py` job.
- `packages/chess-core-py/` also runs the `ml` job, because `premove_ml` imports `premove_chess`. A fixture change also runs the web job, which tests the TypeScript port.
- A change to `ci.yml` or to the script runs every job.
- Main runs every job on every push.
