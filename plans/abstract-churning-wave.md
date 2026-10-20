# Plan: Session 7, Phase B exit

- Status: in progress
- Session: 7
- Task: CI path filters and caching, Dependabot, README "run locally" steps, fresh-clone test
- Branch: feat/phase-b-exit
- Date: 2026-10-21

## Context
- Last row of the Phase B session plan (docs/phase-b-decisions.md, row 7). PR #9 is merged into main (67a89ed).
- Done means for the row: a fresh clone reaches a running stack by following the README alone. A CI run takes under 5 minutes.
- CI today: about 1 min 50 s wall time, but every push runs all 6 jobs. That bills about 9 runner minutes per push (each job rounds up). A docs-only push costs the same as a code push.
- uv and npm caches are already on. The README still says "No code yet" and has no run steps.

## Goal
- Feature-branch pushes run only the jobs whose files changed. Main always runs every job.
- Add the Next.js build cache. Keep the rest of the cache setup.
- Dependabot opens grouped monthly update PRs for Actions, npm, uv and Dockerfiles.
- README tells a new developer how to go from `git clone` to a running stack and green tests.
- Prove it: a fresh clone in a temp folder reaches a running stack with the README alone.

## Steps (in order, with file paths)
1. Create `feat/phase-b-exit` from main. First commit holds the Cowork `docs/issues-log.md` edit and this plan (review change 5).
2. Create `.github/scripts/ci-changes.sh`. It reads changed paths on stdin and prints `python=`, `web=`, `docker=` lines with `true` or `false`.
   - `python`: `api/`, `workers/`, `pyproject.toml`, `uv.lock`, `.python-version`.
   - `web`: `web/`, `packages/`, `package.json`, `package-lock.json`, `.nvmrc`. Also true when `python` is true, because the client drift check reads the API schema.
   - `docker`: true when `python` or `web` is true, or `compose.yaml`, `.dockerignore`, `.env.example` changed.
   - `.github/workflows/ci.yml` or the script itself: all three true.
   - Plain bash and grep, so no new Action. `.gitattributes` keeps it LF.
3. Edit `.github/workflows/ci.yml`:
   - New `changes` job: checkout with `fetch-depth: 0`. On main or `workflow_dispatch`, feed `ci.yml` as the only path, so everything runs. On other branches, feed `git diff --name-only origin/main...HEAD`. This is the whole branch diff against main, not only the last push, so a later docs-only push still re-runs the code jobs. Write the result to `$GITHUB_OUTPUT`.
   - `python` job: `needs: changes`, `if: needs.changes.outputs.python == 'true'`.
   - `web` and `e2e` jobs: same pattern with `outputs.web`.
   - `docker` job: same pattern with `outputs.docker`.
   - `secrets` and `lint` keep running on every push (both take under 15 s and guard every file).
   - Add `actions/cache@v6` for `web/.next/cache` in `web` and `e2e`. Key: OS, `package-lock.json` hash, `hashFiles('web/**/*.ts', 'web/**/*.tsx', 'web/**/*.css', '!web/node_modules/**', '!web/.next/**')`. Restore key without the source hash. Record build time cold and warm in the PR body. Drop the step if Turbopack shows no gain (review change 1).
   - Pin every `uses:` to a full commit SHA with a version comment, from `gh api repos/<owner>/<repo>/commits/<tag> --jq .sha` (review change 3).
   - Keep `concurrency` with `cancel-in-progress` (already there).
4. Check the script locally in Git Bash (commands under "Tests").
5. Create `.github/dependabot.yml` (version 2):
   - `github-actions`, directory `/`, one group for all.
   - `npm`, directory `/` (root lockfile covers both workspaces). Group minor and patch. Majors open alone.
   - `uv`, directory `/` (root `uv.lock`). Group minor and patch.
   - `docker`, directories `/api`, `/workers`, `/web`. One group.
   - Every entry: `schedule.interval: monthly`, `cooldown.default-days: 7`, `open-pull-requests-limit: 5`.
   - Cooldown waits 7 days after a release, so a hijacked package version has time to get pulled.
6. Rewrite `README.md`:
   - Fix the status line (Phase B done: API, worker, web skeleton, schema v1, CI).
   - Add folder rows for `api/`, `workers/`, `web/`, `packages/api-client/`, `compose.yaml`.
   - New "Run locally" section. Prerequisites with versions: Git, Docker Desktop, Node 24 (`.nvmrc`), uv, gitleaks (pre-commit uses the local binary), gh optional.
   - Steps: clone. `cp .env.example .env`. `docker compose up -d`. `uv sync`. `uv run alembic upgrade head`. `npm ci`. `uvx pre-commit install` (review change 2). Each command given once, working in PowerShell and Git Bash. Note PowerShell is the Windows default shell. Start api (`uv run uvicorn premove.main:app --reload --host 127.0.0.1`). Start worker (command from `workers/README.md`). Start web (`npm run dev -w @premove/web`). Open `http://127.0.0.1:3000/status` and expect "ok".
   - "Run tests" section: one-time `createdb` for `premove_test` (from docs/schema-v1.md), `uv run pytest -q`, `uv run mypy`, `npm test -w @premove/web`, `npm run build -w @premove/web`, `npm run e2e -w @premove/web`.
   - "Full stack in Docker" section: `docker compose --profile full up -d --build`, check `docker compose ps` shows healthy.
   - Short "CI" note: which jobs run for which folders, main runs all.
7. Fresh-clone test (manual, recorded in the PR body and session log):
   - Stop the dev stack: `docker compose down` in the repo (keeps volumes). Ports 5432, 6379, 8000, 3000 must be free.
   - `git clone -b feat/phase-b-exit https://github.com/ShrishChauhan/premove.git <scratchpad>/fresh`.
   - Follow the README steps exactly, in a new shell, in the fresh folder. Any missing or wrong step gets fixed in `README.md`, then the test restarts from a new clone.
   - Pass: `/status` shows "ok" and `uv run pytest -q` passes in the fresh clone. Then `docker compose --profile full up -d --build` reaches all healthy.
   - Clean up: `docker compose --profile full down -v` in the fresh clone (its own project name, so its own volumes). Delete the folder. Restart the dev stack.
8. Update docs:
   - `docs/phase-b-decisions.md` CI section: the path rules, "main runs every job", Next.js cache, Dependabot monthly with cooldown.
   - `docs/design-notes.md`: one dated line for these decisions.
   - `docs/issues-log.md`: move the Valkey password and public `/docs` items to Phase F (see Decision 3).
   - `docs/roadmap.md`: mark Phase B done after the fresh-clone test passes (review change 4).
9. Push `feat/phase-b-exit`, open the PR, confirm CI is green with all jobs run (ci.yml changed). Record wall time.
10. Run /handoff.

## Files to create or change
- Create: `.github/scripts/ci-changes.sh`, `.github/dependabot.yml`, this plan file.
- Change: `.github/workflows/ci.yml`, `README.md`, `docs/phase-b-decisions.md`, `docs/design-notes.md`, `docs/issues-log.md`, `docs/session-log.md`, `HANDOFF.md`.
- Estimate: about 250 changed lines.

## Tests (written first for chess logic)
- No chess logic. The filter script is checked by input and expected output, in Git Bash:
  - `printf 'README.md\ndocs/x.md\n' | bash .github/scripts/ci-changes.sh` prints all three `false`.
  - `printf 'api/src/premove/main.py\n'` gives `python=true web=true docker=true`.
  - `printf 'web/app/page.tsx\n'` gives `python=false web=true docker=true`.
  - `printf 'compose.yaml\n'` gives only `docker=true`.
  - `printf '.github/workflows/ci.yml\n'` gives all `true`.
  - Empty input gives all `false`, with exit code 0.
- Dependabot config: `uvx pre-commit run check-yaml --all-files` passes. After merge, Insights > Dependency graph > Dependabot shows no config errors.
- Existing suites unchanged: `uv run pytest -q --tb=short`, `npm test -w @premove/web`, `npm run e2e -w @premove/web`.

## Done means (each check has a command and its expected result)
- `uvx pre-commit run --all-files` passes.
- The six script checks above print the expected lines.
- `gh run view <id> --json jobs` on the PR run: every job `success`, wall time under 5 minutes.
- `gh run view <id> --log --job <changes id>` shows the outputs `python=true web=true docker=true` (ci.yml changed).
- Fresh clone: `/status` shows "ok", `uv run pytest -q` passes, `docker compose --profile full ps` shows all five services healthy. No README step was skipped or changed by hand.
- Proof that skipping works comes after merge: the next docs-only branch shows `python`, `web`, `e2e`, `docker` as skipped. HANDOFF.md lists this check for the next session.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Path filter tool.
   - A: own bash script plus `git diff` (recommended). No third-party Action, about 30 lines, testable on your laptop.
   - B: `dorny/paths-filter` Action. Less code, but a third-party Action reads the repo on every run.
2. Dependabot schedule.
   - A: monthly, grouped, 7-day cooldown (recommended). About 4 PRs a month, about 40 CI minutes.
   - B: weekly. Fresher, but about 4 times the PRs and CI minutes.
   - Security fixes ignore the schedule either way, once alerts are on (Decision 4).
3. The issues log tags "Valkey password" and "hide /docs, /redoc, /openapi.json, /status" for Session 7.
   - Recommend moving both to Phase F (deploy). Nothing is deployed yet. Valkey and the API bind to 127.0.0.1 only. Row 7 does not list them.
4. Turn on Dependabot alerts and security updates in GitHub (Settings > Advanced Security). You click this, it is not a file. Recommend yes.
5. Docker layer cache in CI. Recommend no for now. CI runs under 2 minutes, and it needs one more Action (`docker/setup-buildx-action`).

## Risks and things out of scope
- Skipped jobs show as "skipped", which GitHub counts as passing. Main always runs every job, so main stays fully checked.
- A file outside every pattern (a new top-level folder) triggers no code job. The script's "ci.yml changed" rule does not cover it. New folders need a pattern, so the plan for that folder must edit the script.
- Dependabot branches are named `dependabot/...`, not `feat/...`. They still run CI and still need your merge.
- Dependabot does not update the gitleaks version in `ci.yml`, the pre-commit hook revs, or `uv_build` bounds paired with the uv image tag. Update those by hand.
- Postgres and Valkey image tags in `compose.yaml` and CI services stay on major tags (`postgres:18`, `valkey/valkey:9`). Out of Dependabot scope.
- Out of scope: Docker layer cache, Playwright browser cache, deploy hardening, branch protection.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- Dependabot (GitHub service, built into GitHub, no cost). Listed in the Session 7 row. Reason: keep Actions, npm, uv and base images patched without manual checks.
- No new package, Action or top-level folder. `.github/scripts/` is a new subfolder under `.github/`.

## Review (Cowork, 2026-10-21)
Verdict: approve with changes.

Checked: `on: push` runs on every branch, so Dependabot branches get CI. Compose sets no `container_name` or top-level `name`, so the fresh clone gets its own project and volumes. Path rules cover every code folder, and python implies web, so the drift check and e2e run on API changes.

Required changes:
1. Next.js cache key: `hashFiles` does not expand braces, and `web/**` includes `web/node_modules`. Use `hashFiles('web/**/*.ts', 'web/**/*.tsx', 'web/**/*.css', '!web/node_modules/**', '!web/.next/**')`. Record build time with and without a warm cache in the PR body. If Turbopack shows no gain, drop the cache step and say so.
2. README: pre-commit is not a uv dependency. Use `uvx pre-commit install`, the same as the Done means. Give each command once, in a form that works in PowerShell and Git Bash (`cp` works in both). Note that the Windows default shell is PowerShell.
3. Pin every `uses:` in ci.yml to a full commit SHA with a version comment, for example `actions/checkout@<sha> # v7.x.y`. Dependabot's `github-actions` entry updates SHA pins and their comments. Pinning blocks a moved tag from running new code in CI. Get each SHA with `gh api repos/<owner>/<repo>/commits/<tag> --jq .sha`.
4. `docs/roadmap.md`: mark Phase B done after the fresh-clone test passes.
5. Commit the uncommitted `docs/issues-log.md` edit in the first commit. Cowork closed the three Session 6b items on main.

Decisions: accept all 5 as recommended. Decision 4 is a click for Shrish after merge: Settings > Advanced Security, turn on Dependabot alerts and security updates.

Notes:
- The fresh-clone test is the most important check in Phase B. Do not shortcut it. Each README fix restarts from a new clone.
- The issues-log move in step 8 keeps the placeholder-credentials reminder open. It stays until the one-run `.env` before production.
