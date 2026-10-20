# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-20
- Task: Session 2 (API skeleton)
- Branch: feat/api-skeleton
- Status: done. PR #2 open (https://github.com/ShrishChauhan/premove/pull/2), awaiting Cowork merge review.

## Done
- `premove` package in `api/src/premove/`: `main.py` (`create_app`, `MODULE_ROUTERS`), `settings.py` (`Settings`, `get_settings`).
- `auth/dependencies.py`: `require_user` returns 401 with `WWW-Authenticate: Bearer` for every request.
- `health/router.py`: `postgres_is_up` (asyncpg `SELECT 1`), `GET /healthz` gives 200 or 503.
- Empty modules: importer, profile, planner, sessions, coach.
- Root `dev` group: pytest, httpx, mypy, ruff 0.17.1. mypy strict with the Pydantic plugin.
- CI job `python` (uv sync --locked, mypy, pytest). Run 39407300048 green: secrets, lint, python.
- Cowork review changes 1 and 2 applied in 9465ede. `.claude/commands/pickup.md` synced from setup/.
- Manual check: with Postgres down, `curl.exe -i http://127.0.0.1:8000/healthz` returned 503. The log showed only `TimeoutError`.

## In progress (exact stopping point)
- None. Waiting on Cowork review of `git diff main...feat/api-skeleton`.

## Decisions made (also logged in docs/design-notes.md if they change a plan)
- All four plan Decisions accepted: asyncpg, deny-all `require_user`, `importer`, Postgres in CI from Session 5.
- `[tool.ruff] src = ["api/src"]` so ruff treats `premove` as first-party.

## Files changed
- Created: `api/src/premove/**`, `api/tests/conftest.py`, `test_auth.py`, `test_health.py`
- Changed: `pyproject.toml`, `api/pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml`, `.claude/commands/pickup.md`
- Changed: HANDOFF.md, CLAUDE.md, docs/issues-log.md, docs/design-notes.md, docs/session-log.md, the session 2 plan
- Cowork edits committed: CLAUDE.md, docs/issues-log.md, setup/claude-commands/pickup.md

## Open problems / failing tests
- No failing tests. `uv run pytest -q`: 7 passed, 1 warning (Starlette prefers httpx2).
- `uv run mypy`, `ruff check`, `ruff format --check`, `pre-commit run --all-files`: all pass.
- Open issues in docs/issues-log.md: public /docs and /openapi.json (Session 7), httpx2 warning.

## Next step (first thing the next session does)
1. Cowork reviews PR #2. Shrish merges with Squash and merge.
2. Start Session 3 (feat/worker-skeleton, docs/phase-b-decisions.md row 3) with /pickup in plan mode.
