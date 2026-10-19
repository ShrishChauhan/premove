# Plan: repo skeleton

- Status: draft
- Session: 1
- Task: git init, folders, hygiene files, version pins, uv and npm workspaces, pre-commit, first CI workflow
- Branch: feat/repo-skeleton (from a one-commit main)
- Date: 2026-10-20

## Context
- The folder holds docs only and is not a git repo. The GitHub remote ShrishChauhan/premove exists and is empty.
- This session sets the base every later session builds on. Scope is docs/phase-b-decisions.md row 1.
- Checked today: uv 0.13.1, node 24.18.0, npm 11.16.0, git 2.55.0 work.
- gitleaks 8.30.1 is installed but not on this session's PATH. pre-commit is not installed.
- `.claude/commands/` and `.claude/settings.json` exist already (HANDOFF step 0 is done).

## Goal
- A git repo where `.env` can never be committed and secrets are blocked before commit.
- Empty uv and npm workspaces, pinned Python and Node versions.
- CI on GitHub runs gitleaks and lint and is green on the first push.

## Steps (in order, with file paths)
1. Restart Claude Code first (see Decision 2). Check `gitleaks version` prints 8.30.1.
2. `uv tool install pre-commit`. Check `pre-commit --version` prints a version.
3. `git init -b main`. Write `.gitignore`. Commit it alone on main: "chore: add .gitignore".
   This makes `.env` ignored from the first commit.
4. `git switch -c feat/repo-skeleton`.
5. Write hygiene files: `.gitattributes` (`* text=auto eol=lf`, binary types for png and excalidraw), `.editorconfig` (LF, utf-8, 2 spaces, 4 for Python).
6. Write `.env.example` with placeholder keys only: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`, `VALKEY_URL`. Values like `changeme`.
7. Write version pins: `.python-version` (`3.13`), `.nvmrc` (`24`).
8. uv workspace:
   - `pyproject.toml` at root: virtual workspace (no `[project]`), `members = ["api", "workers"]`, `[tool.ruff]` with target py313 and line length 100.
   - `api/pyproject.toml` (`premove-api`) and `workers/pyproject.toml` (`premove-workers`): name, version 0.0.0, `requires-python = ">=3.13"`, no dependencies.
   - Run `uv lock`. It writes `uv.lock`. uv downloads Python 3.13 if needed.
9. npm workspaces:
   - `package.json` at root: `private: true`, `workspaces: ["web", "packages/api-client"]`, `engines.node >=24`.
   - `web/package.json` (`@premove/web`) and `packages/api-client/package.json` (`@premove/api-client`): private, version 0.0.0, no dependencies.
   - Run `npm install --silent`. It writes `package-lock.json`.
10. `.pre-commit-config.yaml`:
    - gitleaks repo, hook `gitleaks-system` (uses the installed binary).
    - astral-sh/ruff-pre-commit: `ruff-check --fix`, `ruff-format`.
    - pre-commit/pre-commit-hooks: `trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-toml`, `check-json`, `check-merge-conflict`, `check-added-large-files` (500 KB), `mixed-line-ending --fix=lf`.
    - Exclude `diagrams/` from whitespace fixers so generated files stay untouched.
    - Run `pre-commit autoupdate` to pin the newest tags. Run `pre-commit install`.
11. `pre-commit run --all-files`. Fix what it reports. Expected: ruff fixes in `tools/excalidraw_convert.py`, whitespace in docs. Rerun until it passes.
12. `.github/workflows/ci.yml`, triggers: push to any branch, pull_request to main. `concurrency` cancels superseded runs.
    - Job `secrets`: checkout with `fetch-depth: 0`, download gitleaks 8.30.1 linux x64 release, check its SHA256, run `gitleaks git --redact -v`.
    - Job `lint`: checkout, `astral-sh/setup-uv`, `SKIP=gitleaks-system uvx pre-commit run --all-files --show-diff-on-failure`. Cache `~/.cache/pre-commit`.
    - Both on `ubuntu-24.04`. Expected run time under 2 minutes.
13. Fake key test (see Tests). Then commit the branch in small commits: hygiene files, workspaces, pre-commit, CI.
14. Shrish runs the outward-facing steps with `!`:
    - `git remote add origin https://github.com/ShrishChauhan/premove.git`
    - `git push -u origin main` then `git push -u origin feat/repo-skeleton`
15. Watch CI with `gh run watch`. Fix and push again until green.
16. Open the PR with `gh pr create --base main` (Shrish runs it). Cowork reviews the diff. Merge after approval. Then /handoff.

## Files to create or change
- Create: `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example`, `.python-version`, `.nvmrc`
- Create: `pyproject.toml`, `uv.lock`, `api/pyproject.toml`, `workers/pyproject.toml`
- Create: `package.json`, `package-lock.json`, `web/package.json`, `packages/api-client/package.json`
- Create: `.pre-commit-config.yaml`, `.github/workflows/ci.yml`
- Change: `tools/excalidraw_convert.py` and docs only where ruff or whitespace hooks require it
- Estimate: about 150 hand-written lines plus two lockfiles

## Tests (written first for chess logic)
- No chess logic this session. The checks below are the tests.
- Fake key test:
  1. Write `gitleaks-probe.txt` with a GitHub token pattern `ghp_` plus 36 random characters, built at run time.
  2. `git add gitleaks-probe.txt` then `git commit -m "probe"`.
  3. Expect: commit fails, gitleaks reports 1 leak, `git log --oneline -n 1` is unchanged.
  4. `git restore --staged gitleaks-probe.txt` then delete the file.
- `.env` test: create `.env` with `X=1`. `git status --porcelain` must not list it. Delete it after.

## Done means (each check has a command and its expected result)
- `pre-commit run --all-files` prints Passed or Skipped for every hook.
- Fake key commit exits non-zero and leaves `git log` unchanged.
- `git check-ignore .env` prints `.env`. `git check-ignore .env.example` prints nothing.
- `uv lock --check` exits 0. `npm ls --workspaces` lists both workspaces.
- `git log --oneline -n 15` on main shows one commit with `.gitignore` only.
- `gh run list --branch feat/repo-skeleton -L 1` shows `completed success`.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Which gitleaks hook runs locally.
   - Options: `gitleaks-system` (uses the installed exe) or `gitleaks` (builds from source, needs Go).
   - Recommend `gitleaks-system`. You already have the exe. Go would be a new tool.
2. How this session finds gitleaks on PATH.
   - Options: restart Claude Code from a new terminal, or prepend the WinGet folder to PATH in each command.
   - Recommend restart. The git hook also needs gitleaks on PATH every time you commit.
3. What the first commit on main holds.
   - Options: `.gitignore` only, or `.gitignore` plus the existing docs.
   - Recommend `.gitignore` only. Main then receives everything else through this branch with green CI.
4. How CI runs gitleaks.
   - Options: download the pinned release binary, or use `gitleaks/gitleaks-action`.
   - Recommend the binary. Same version as local, no third-party action, no license key question.

## Risks and things out of scope
- Risk: `core.autocrlf` on Windows could flip line endings. `.gitattributes` overrides it. Check `git ls-files --eol` after the first commit.
- Risk: the gitleaks default rules ignore well-known example keys. The probe uses a random token, so the rule fires.
- Risk: ruff may report many issues in `tools/excalidraw_convert.py`. If fixes go beyond auto-fix, ask before editing by hand.
- Risk: GitHub Free does not enforce branch protection on private repos. Green CI before merge stays a habit.
- Out of scope: FastAPI app, Taskiq, Compose, mypy, eslint, prettier, Vitest, CI path filters, Dependabot, README run steps. These belong to sessions 2 to 7.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- pre-commit (MIT), installed with `uv tool install`. Listed in phase-b-decisions.md. Runs the git hooks.
- Pre-commit hook repos: gitleaks (MIT), ruff-pre-commit (MIT), pre-commit-hooks (MIT). Listed in phase-b-decisions.md.
- GitHub Actions: `actions/checkout`, `astral-sh/setup-uv`, `actions/cache` (all MIT). Standard, no extra service.
- Top-level folders: `api/`, `workers/` (uv workspace members), `web/`, `packages/` (npm workspace members), `.github/` (CI). All named in phase-b-decisions.md. Each holds only a manifest this session.

## Review (Cowork, 2026-10-20)
- Verdict: approve with changes
- Checklist: scope, fixed decisions, dependencies, licenses, size and done checks pass. Items below fix gaps.

Required changes:
1. List the `.gitignore` contents in step 3. At least: `.env`, `.env.*`, `!.env.example`, `node_modules/`, `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `.next/`, `dist/`, `build/`, `coverage/`, `data/`, `*.parquet`, `*.pgn`, `*.zst`, `.claude/settings.local.json`, `Thumbs.db`, `.DS_Store`.
2. Add a step that commits the existing project files on the branch as their own commit: `CLAUDE.md`, `README.md`, `HANDOFF.md`, `docs/`, `diagrams/`, `tools/`, `setup/`, `plans/`, `.claude/commands/`, `.claude/settings.json`. Run pre-commit on them first. Today the plan never commits them.
3. CI triggers: run on `push` to all branches plus `workflow_dispatch`. Drop the `pull_request` trigger. Both together run every PR commit twice and spend free minutes. PR checks still show from the push run.
4. CI security: add `permissions: contents: read` at the top of `ci.yml`.
5. gitleaks in CI: hard-code the expected SHA256 of the 8.30.1 linux x64 archive in the workflow. Do not fetch the checksum file at run time. A checksum from the same download proves nothing.
6. `.gitattributes`: keep `.excalidraw` and `diagrams/source/*.json` as text with `eol=lf` (they are JSON). Mark only `*.png` and other images as binary.
7. `trailing-whitespace` hook: add `args: [--markdown-linebreak-ext=md]` so Markdown line breaks survive.

Notes (no change needed):
- `gitleaks git` and the `gitleaks-system` hook exist in 8.30.x. The `ghp_` probe matches the github-pat rule.
- Restart Claude Code from a new terminal before step 1, as Decision 2 says. Approve all four Decisions for Shrish as recommended.
- Merge the PR with "Squash and merge" so main gets one clean commit per session.
- Workflow note: at "Ready to code?", pick the keep-planning option, not approve. The rule in CLAUDE.md stopped coding this time, which is the backstop working.
