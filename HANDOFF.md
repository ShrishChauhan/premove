# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: Focus check-in PR 1. Plan: `plans/the-focus-check-in-row-delegated-whistle-of-edfa812b-53cd-4978-8ba9-0628f5efec55.md`.
- Branch: feat/focus-check-in. PR #120 open, CI green (python, web, e2e, docker, lint, secrets).
- Status: PR 1 done. Waits for Cowork diff review and merge. Plan status: in progress, PR 1 (steps 1 to 11) done.

## Done
- `api/src/premove/focus/proposal.py`: `KindEvidence`, `evidence`, `rank`, `MIN_MISSES`, `ROUND_ORDER`.
- `api/src/premove/focus/templates.py`: `LABELS`, `evidence_text`, `offer_text`, `confirm_text`, `no_pattern_text`, `ASK`, `NO_GAMES`. Cowork which_blunder wording applied.
- `api/src/premove/focus/checkin.py`: `CheckIn`, `Proposal`, `Choice`, `check_in(moves, games)`.
- `UserFocus` model, migration `82a75133edfe_user_focus.py`, 4 checks, `ix_user_focus_user_agreed`.
- `store.py`: `_moves` renamed `recent_moves`. `active_focus(conn, user_id, day)`. `load_inputs` passes the focus (7 queries).
- `today.py` `_read_statement`: focus agreed after `created_at` marks an unstarted row stale.
- Tests: `test_focus_proposal.py`, `test_schema_focus.py`, store and today additions.
- Docs: schema-v1, phase-d Focus check-in section and done line, glossary, ARCHITECTURE, design-notes.

## In progress (exact stopping point)
- None. PR 1 complete. PR 2 not started.

## Decisions made
- Source lines 425 incl. 60-line migration. Store and today kept in PR 1 per task scope.
- `source_for` (derive proposed, alternative, chosen) waits for PR 2.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 Focus check-in PR 1, 2 lines.

## Tests
- `uv run pytest -q api/tests`: 692 passed. mypy and ruff clean. Alembic round trip ok. CI green on #120.

## Next step (first thing the next session does)
1. After Shrish merges #120: /pickup PR 2 `feat/focus-check-in-api`. Include `GET /focus` (Cowork required change).
