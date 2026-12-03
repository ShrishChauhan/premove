# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-03
- Task: F7 authorization tests. Plan `plans/phase-f-session-f7-nested-clarke-of-7060adb3-df00-4c4a-a56c-38dc6dd8caaf.md`.
- Branch: feat/authz-tests. PR #129 open, CI green.
- Status: done. Waits for Cowork diff review and merge.

## Done
- `api/tests/test_authz.py`: `Case`, `World`, `CASES` (23 routes, 24 cases), `snapshot`, `markers`, `test_a_cannot_reach_b`, `test_every_signed_in_route_has_a_case` (asserts `/me` and at least 20 routes).
- `api/tests/conftest.py`: `dependency_calls`, `api_routes` (via `iter_route_contexts`), `signed_in_routes`.
- `api/tests/test_auth.py`: `test_every_route_requires_auth_except_public` now walks real routes. The old walk saw 0.
- `api/tests/user_seed.py`: `seed`, `two_users` moved from `test_privacy.py` (Decision 1 B).
- Hand checks: all 23 routes 401 signed out. Guard fails on a missing case. Marker check trips on B's data.
- Docs: ARCHITECTURE deny-by-default line, add-an-api-module step 5, issues-log, design-notes, CLAUDE.md lesson replaced.

## In progress (exact stopping point)
- None. F7 complete.

## Decisions made
- Decision 1 B, Decisions 2 and 3 as recommended. Stale include_router lesson replaced after a check on FastAPI 0.163.1.

## Open problems / failing tests
- No failing tests. No leak found. No api/src change.
- Issues: docs/process/issues-log.md, 2026-12-03 F7, 4 lines. Open: hide `POST /jobs/ping` in production. Fix the stale include_router comment in `main.py` `create_app`.
- `docs/design/` and `Claude outputs/` stay untracked on disk. Not this task's files.

## Tests
- `uv run pytest -q api/tests`: 820 passed (Docker Postgres, stopped after).
- `ruff check`, `ruff format --check`, `mypy api/src api/tests`: clean.
- CI on #129: all jobs green. chess-core-py and ml skipped (paths).

## Next step (first thing the next session does)
1. Shrish merges #129 with tools/merge-pr.ps1 after Cowork review.
2. /pickup a small PR: hide `POST /jobs/ping` when APP_ENV=production, fix the `main.py` comment.
