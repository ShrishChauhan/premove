# Plan: repo skeleton

- Status: approved (supersedes plans/elegant-sauteeing-pelican.md)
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
- Existing files to commit: `CLAUDE.md`, `README.md`, `HANDOFF.md`, `docs/`, `diagrams/`, `tools/`, `setup/`, `plans/`, `.claude/commands/`, `.claude/settings.json`.
- Largest existing file is a 414 KB png. All files pass the 500 KB limit.
- This revision applies Cowork review changes 1 to 7 and accepts all four Decisions as recommended.

## Goal
- A git repo where `.env` can never be committed and secrets are blocked before commit.
- All existing project files committed on the branch after a secrets and lint pass.
- Empty uv and npm workspaces, pinned Python and Node versions.
- CI on GitHub runs gitleaks and lint and is green on the first push.

## Steps (in order, with file paths)
1. Restart Claude Code from a new terminal first (Decision 2). Check `gitleaks version` prints 8.30.1.
2. `uv tool install pre-commit`. Check `pre-commit --version` prints a version.
3. `git init -b main`. Write `.gitignore` with these lines:
   - Secrets: `.env`, `.env.*`, `!.env.example`
   - Node and Next: `node_modules/`, `.next/`, `dist/`, `build/`, `coverage/`
   - Python: `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`
   - Data: `data/`, `*.parquet`, `*.pgn`, `*.zst`
   - Local tools and OS: `.claude/settings.local.json`, `Thumbs.db`, `.DS_Store`
   - Commit it alone on main: "chore: add .gitignore". This makes `.env` ignored from the first commit.
4. `git switch -c feat/repo-skeleton`.
5. Write hygiene files:
   - `.gitattributes`: `* text=auto eol=lf`. Keep `*.excalidraw`, `*.json` and `*.svg` as text with `eol=lf`. Mark `*.png`, `*.jpg`, `*.jpeg`, `*.gif`, `*.webp`, `*.ico` as `binary`.
   - `.editorconfig`: LF, utf-8, 2 spaces, 4 for Python.
6. Write `.env.example` with placeholder keys only: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`, `VALKEY_URL`. Values like `changeme`.
7. Write version pins: `.python-version` (`3.13`), `.nvmrc` (`24`).
8. `.pre-commit-config.yaml`:
   - gitleaks repo, hook `gitleaks-system` (uses the installed binary).
   - astral-sh/ruff-pre-commit: `ruff-check --fix`, `ruff-format`.
   - pre-commit/pre-commit-hooks: `trailing-whitespace` with `args: [--markdown-linebreak-ext=md]`, `end-of-file-fixer`, `check-yaml`, `check-toml`, `check-json`, `check-merge-conflict`, `check-added-large-files` (500 KB), `mixed-line-ending --fix=lf`.
   - Exclude `diagrams/` from whitespace fixers so generated files stay untouched.
   - Run `pre-commit autoupdate` to pin the newest tags. Run `pre-commit install`.
   - Note: ruff needs `[tool.ruff]` from step 10. Until then ruff uses its defaults.
9. Commit 1 on the branch: hygiene files and pre-commit config. Message "chore: add hygiene files and pre-commit hooks".
10. Write root `pyproject.toml` now, so ruff settings apply to existing Python code in step 11:
    - Virtual workspace (no `[project]`), `members = ["api", "workers"]`, `[tool.ruff]` with target py313 and line length 100.
11. Commit 2 on the branch: existing project files.
    - `git add CLAUDE.md README.md HANDOFF.md docs diagrams tools setup plans .claude/commands .claude/settings.json`
    - Check `git status --porcelain` shows no `.env` or `settings.local.json`.
    - Run `pre-commit run` (staged files). Fix what it reports. Expected: ruff fixes in `tools/excalidraw_convert.py`, whitespace in docs. `git add` the fixes. Rerun until it passes.
    - Commit: "docs: add project docs, diagrams and tooling". gitleaks scans every file in this commit.
12. uv workspace members:
    - `api/pyproject.toml` (`premove-api`) and `workers/pyproject.toml` (`premove-workers`): name, version 0.0.0, `requires-python = ">=3.13"`, no dependencies.
    - Run `uv lock`. It writes `uv.lock`. uv downloads Python 3.13 if needed.
13. npm workspaces:
    - `package.json` at root: `private: true`, `workspaces: ["web", "packages/api-client"]`, `engines.node >=24`.
    - `web/package.json` (`@premove/web`) and `packages/api-client/package.json` (`@premove/api-client`): private, version 0.0.0, no dependencies.
    - Run `npm install --silent`. It writes `package-lock.json`.
14. Commit 3: root `pyproject.toml`, workspaces and both lockfiles. Message "chore: add uv and npm workspaces".
15. Get the gitleaks 8.30.1 linux x64 SHA256 once, at authoring time:
    - `gh release download v8.30.1 -R gitleaks/gitleaks -p "gitleaks_8.30.1_checksums.txt"` into the scratchpad.
    - Copy the `linux_x64.tar.gz` hash into the workflow as a literal. Delete the downloaded file.
16. `.github/workflows/ci.yml`:
    - Top level: `permissions: contents: read`.
    - Triggers: `push` to all branches and `workflow_dispatch`. No `pull_request` trigger. PR checks show from the push run.
    - `concurrency` cancels superseded runs per branch.
    - Job `secrets`: checkout with `fetch-depth: 0`. Download the 8.30.1 linux x64 archive. Run `echo "<hard-coded sha256>  gitleaks_8.30.1_linux_x64.tar.gz" | sha256sum -c -`. Then `gitleaks git --redact -v`.
    - Job `lint`: checkout, `astral-sh/setup-uv`, `SKIP=gitleaks-system uvx pre-commit run --all-files --show-diff-on-failure`. Cache `~/.cache/pre-commit`.
    - Both on `ubuntu-24.04`. Expected run time under 2 minutes.
17. `pre-commit run --all-files` across the whole repo. Fix and rerun until it passes.
18. Run the fake key test and `.env` test (see Tests). Then commit 4: "ci: add gitleaks and lint workflow".
19. Shrish runs the outward-facing steps with `!`:
    - `git remote add origin https://github.com/ShrishChauhan/premove.git`
    - `git push -u origin main` then `git push -u origin feat/repo-skeleton`
20. Watch CI with `gh run watch`. Fix and push again until green.
21. Shrish opens the PR with `gh pr create --base main`. Cowork reviews the diff. Merge with "Squash and merge" after approval. Then /handoff.

## Files to create or change
- Create: `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example`, `.python-version`, `.nvmrc`
- Create: `pyproject.toml`, `uv.lock`, `api/pyproject.toml`, `workers/pyproject.toml`
- Create: `package.json`, `package-lock.json`, `web/package.json`, `packages/api-client/package.json`
- Create: `.pre-commit-config.yaml`, `.github/workflows/ci.yml`
- Commit unchanged (first time in git): `CLAUDE.md`, `README.md`, `HANDOFF.md`, `docs/`, `diagrams/`, `tools/`, `setup/`, `plans/`, `.claude/commands/`, `.claude/settings.json`
- Change: `tools/excalidraw_convert.py` and docs only where ruff or whitespace hooks require it
- Estimate: about 170 hand-written lines plus two lockfiles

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
- `git ls-files CLAUDE.md docs .claude/settings.json` lists the existing files. `git ls-files .claude/settings.local.json` prints nothing.
- `git ls-files --eol diagrams` shows `i/lf` for `.excalidraw`, `.json` and `.svg`, and `-text` for `.png`.
- `uv lock --check` exits 0. `npm ls --workspaces` lists both workspaces.
- Before merge: `git log --oneline -n 15 main` shows one commit with `.gitignore` only.
- `grep -c "sha256sum -c" .github/workflows/ci.yml` prints 1. The workflow fetches no checksum file.
- `gh run list --branch feat/repo-skeleton -L 1` shows `completed success`.

## Decisions for Shrish (plain language: options, recommendation, why)
All four accepted as recommended by Cowork on 2026-10-20.
1. Which gitleaks hook runs locally. Accepted: `gitleaks-system`. You already have the exe. Go would be a new tool.
2. How this session finds gitleaks on PATH. Accepted: restart Claude Code from a new terminal. The git hook needs gitleaks on PATH at every commit.
3. What the first commit on main holds. Accepted: `.gitignore` only. Main receives everything else through this branch with green CI.
4. How CI runs gitleaks. Accepted: download the pinned release binary and check a hard-coded SHA256. Same version as local, no third-party action.

## Risks and things out of scope
- Risk: `core.autocrlf` on Windows could flip line endings. `.gitattributes` overrides it. Check `git ls-files --eol` after commit 2.
- Risk: the gitleaks default rules ignore well-known example keys. The probe uses a random token, so the rule fires.
- Risk: ruff may report many issues in `tools/excalidraw_convert.py`. If fixes go beyond auto-fix, ask before editing by hand.
- Risk: gitleaks may flag text in existing docs during commit 2. Stop and show Shrish the finding before any allowlist.
- Risk: GitHub Free does not enforce branch protection on private repos. Green CI before merge stays a habit.
- Out of scope: FastAPI app, Taskiq, Compose, mypy, eslint, prettier, Vitest, CI path filters, Dependabot, README run steps. These belong to sessions 2 to 7.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- pre-commit (MIT), installed with `uv tool install`. Listed in phase-b-decisions.md. Runs the git hooks.
- Pre-commit hook repos: gitleaks (MIT), ruff-pre-commit (MIT), pre-commit-hooks (MIT). Listed in phase-b-decisions.md.
- GitHub Actions: `actions/checkout`, `astral-sh/setup-uv`, `actions/cache` (all MIT). Standard, no extra service.
- Top-level folders: `api/`, `workers/` (uv workspace members), `web/`, `packages/` (npm workspace members), `.github/` (CI). All named in phase-b-decisions.md. Each holds only a manifest this session.

## Review changes applied (from the Cowork review of plans/elegant-sauteeing-pelican.md)
1. `.gitignore` contents listed: step 3.
2. Existing project files committed after a pre-commit pass: step 11.
3. CI triggers are `push` and `workflow_dispatch`, no `pull_request`: step 16.
4. `permissions: contents: read` at the top of `ci.yml`: step 16.
5. gitleaks SHA256 hard-coded in the workflow, fetched once at authoring time: steps 15 and 16.
6. `.excalidraw`, `.json` and `.svg` stay text with `eol=lf`. Only images are binary: step 5.
7. `trailing-whitespace` uses `--markdown-linebreak-ext=md`: step 8.
- Also applied from the review notes: "Squash and merge" in step 21.

## Review (Cowork, 2026-10-20, second pass)
- Verdict: approve
- All 7 required changes from the first review are in steps 3, 5, 8, 11, 15 and 16. The 4 Decisions are accepted.
- Notes (no change needed):
  - Step 1 is already done: this session started from a new terminal and gitleaks prints 8.30.1.
  - Step 15 fetches the checksum file once from GitHub. If auto mode blocks it, ask Shrish to run it with `!`.
  - If gitleaks flags anything in existing docs at step 11, stop and show it, as the Risks section says.
  - Set Status to approved when building starts. plans/elegant-sauteeing-pelican.md stays as the superseded draft.

## Merge review (Cowork, 2026-10-20)
- Verdict: merge approved (diff checklist in docs/review-checklist.md passes).
- Files match the plan. No new dependencies. Both lockfiles hold only the empty workspaces.
- No `.env`, `settings.local.json` or probe file is tracked. The CI gitleaks checksum is a literal.
- 11,535 added lines, but about 11,300 are existing docs and diagrams. Hand-written config is about 200 lines.
- The reworded Data row keeps the same facts.
- Later, not now: pin GitHub Actions to commit SHAs (Session 7 hardening).
- Run /handoff on the branch before merging, so HANDOFF.md, the session log and this plan's Status land in the same squash.
