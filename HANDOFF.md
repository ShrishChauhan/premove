# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: D3 follow-up PR 3, remove the nightly sync. Plan: `plans/the-d3-follow-up-*.md` (option A).
- Branch: feat/remove-nightly-sync (PR #103, base main)
- Status: PR 3 done. CI green. PR 4 (guest attempts to rows) not started.

## Done
- `workers/src/premove_workers/tasks.py`: deleted `nightly_sync`, `NIGHTLY_SYNC_CRON` and its registration. `CUE_TICK` is the only cron.
- `api/src/premove/jobs/names.py`: deleted `NIGHTLY_SYNC`.
- `api/src/premove/importer/sync.py`: deleted `sync_all`, `SyncSummary`, `ACCOUNT_PAUSE_S`, unused imports and logger. Kept `sync_account`, `import_lines`, `Connect`.
- `api/src/premove/importer/lichess.py`: module docstring no longer says "nightly".
- Tests: `workers/tests/test_tasks.py` (no nightly task, one cron). `api/tests/test_sync.py`: 3 `sync_all` tests removed, failed-export test calls `sync_account`.
- Docs: coach-and-scale-design.md 5.3, design-notes.md, phase-d-decisions.md, ARCHITECTURE.md, plan Status.

## In progress (exact stopping point)
- None. PR #103 waits for Cowork review.

## Decisions made
- `Connect` stays in `sync.py`. `push/cues.py` imports it. The move to `db/engine.py` belonged to option B.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 D3 follow-up PR 3, 3 lines for Cowork.

## Tests
- Local: ruff check and format clean. `uv run mypy` 105 files clean. `workers/tests` 5 passed. `test_sync.py` collects 8.
- Docker skipped (claude.exe running). CI on PR #103: python (DB tests), web, e2e, docker, lint, secrets pass.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/remove-nightly-sync`.
2. Shrish merges with tools/merge-pr.ps1.
3. Next session: PR 4 (guest attempts to rows) from main.
