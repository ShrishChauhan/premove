# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-03
- Task: hide dev routes in production. No plan file (small task, user waived it).
- Branch: feat/hide-dev-routes. PR #130 open, CI green.
- Status: done. Waits for Cowork diff review and merge.

## Done
- `api/src/premove/main.py`: `LOCAL_ONLY_ROUTERS = [jobs_router]`. `create_app` skips them when `APP_ENV=production`. They stay in `MODULE_ROUTERS`.
- `main.py` comment: FastAPI 0.163 nests included routers, so later routes still get the router dependencies. Checked on 0.163.1.
- `api/tests/test_production_mode.py`: `test_ping_route_listed_locally`, `test_ping_route_vanishes_in_production` (404).
- `api/tests/test_authz.py`: `test_every_signed_in_route_has_a_case` runs for local and production. `LOCAL_ONLY` set.
- Docs: ARCHITECTURE jobs row, rate-limits.md ping row, issues-log: both F7 lines fixed.

## In progress (exact stopping point)
- None. Task complete.

## Decisions made
- Dev routes stay in `MODULE_ROUTERS` so the deny-by-default test still covers them.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-03 hide-dev-routes, 1 line (DB tests ran in CI only).
- `docs/design/` and `Claude outputs/` stay untracked on disk. Not this task's files.

## Tests
- Local: test_production_mode, authz guard (both modes), test_jobs, test_auth: 16 passed. No Docker, DB cases skipped locally.
- `ruff check`, `ruff format --check`, `mypy api/src api/tests`: clean.
- CI on #130: all jobs green. chess-core-py and ml skipped (paths).

## Next step (first thing the next session does)
1. Shrish merges #130 with tools/merge-pr.ps1 after Cowork review.
2. /pickup the next roadmap task (docs/product/roadmap.md).
