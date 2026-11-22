# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-23
- Task: D3 part 2, plan plans/d3-part-2-feat-nightly-sync-jo-bright-liskov-of-c3307c22-d66b-4a69-9bad-bcdf593ceedb.md
- Branch: feat/nightly-sync-job (PR #70, CI green)
- Status: done. Waiting for Cowork diff review.

## Done
- `api/src/premove/importer/sync.py`: `game_row`, `chunks`, `sync_account` (200 lines per insert), `sync_all` (one transaction per account, `ACCOUNT_PAUSE_S = 2`).
- `sync_all`: `LichessExportError` and `httpx.HTTPError` roll back that account. A second 429 stops the run. Logs hold counts, ids and error type names only.
- `premove.nightly_sync` in `jobs/names.py`. `workers/.../tasks.py`: `nightly_sync`, `register`, `NIGHTLY_SYNC_CRON = "0 2 * * *"`. `worker.py`: `scheduler`.
- `compose.yaml`: `scheduler` service, `full` profile, 128 MB.
- Docs: workers README, getting-started, ARCHITECTURE, phase-d decisions, design-notes.

## In progress (exact stopping point)
- None.

## Decisions made
- Cowork accepted all 4: JSON reader in `sync.py`, scheduler service now, 02:00 UTC, 200 lines per statement.
- Shrish skipped the step 8 live check. No Lichess account was linked or called.

## Open problems / failing tests
- No failing tests.
- Issues this session: docs/process/issues-log.md, 2026-11-23 Session D3 part 2, 5 lines.
- Size: 811 changed lines without the plan, over the 450 cap. 423 are tests. Cowork decides.

## Tests
- `uv run pytest -q --tb=short`: 203 passed (31 new). Postgres in Docker, now stopped.
- `uv run mypy`, `ruff check`, `ruff format --check`: clean. pre-commit: all pass.
- `taskiq scheduler premove_workers.worker:scheduler` starts and loads the schedule.
- CI on PR #70: all jobs green.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/nightly-sync-job`. Shrish merges #70 with Squash and merge.
2. D3 part 3 (`feat/move-facts-upload`) per `docs/product/phase-d-decisions.md`.
