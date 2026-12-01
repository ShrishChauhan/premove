# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Focus check-in PR 2. Plan: `plans/focus-check-in-pr-2-nifty-walrus-of-68bee884-472e-45c4-8cd4-c76a3b3e91b9.md`.
- Branch: feat/focus-check-in-api. PR #121 open, CI green (python, web, e2e, docker, lint, secrets).
- Status: done. Waits for Cowork diff review and merge. Plan status: done.

## Done
- `api/src/premove/focus/router.py`: `GET /focus`, `GET /focus/check-in`, `PUT /focus` (201 new, 200 repeat). Registered in `main.py`.
- `api/src/premove/focus/store.py`: `focus_status` (one query, SQL local day), `read_timezone(lock=)`, `active_row`, `insert_focus`, `FocusRow`.
- `api/src/premove/focus/schemas.py`: `FocusActive`, `FocusStatus`, `FocusProposal`, `FocusChoice`, `CheckInAnswer`, `FocusBody`, `FocusSaved`.
- `proposal.py`: `source_for`, `FocusSource`. `_key` raises `ValueError`.
- `sessions/store.py`: `recent_moves` returns `RecentMoves(games, moves)`. `today.py` docstring rewrapped.
- Cowork changes: repeat of the active kind on any day gives 200, no row. DB test: every stored zone in `pg_timezone_names` (none missing).
- Tests: `test_focus_routes.py` (26), `test_focus_proposal.py`, `test_session_store.py` additions.
- Client regenerated. Docs: phase-d, design-notes, ARCHITECTURE.

## In progress (exact stopping point)
- None. PR 2 complete. PR 3 not started.

## Decisions made
- Shrish approved Decision 1 (200 on repeat) and Decision 2 (row lock on users).
- Literal named `FocusSource`, not `Source`: the sessions `Source` schema already exists.
- `agreed_at` uses the DB default `now()`. Ties break on uuidv7 `id`.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Focus check-in PR 2, 2 lines.

## Tests
- `uv run pytest -q api/tests`: 726 passed. mypy and ruff clean. CI green on #121.

## Next step (first thing the next session does)
1. After Shrish merges #121: /pickup PR 3 `feat/focus-check-in-web` from main (the /focus page and home link).
