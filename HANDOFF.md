# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-27
- Task: D5 guest part 1 of 3. Plan plans/d5-guest-per-docs-product-phas-wiggly-snail-of-ac0f2501-cabc-49c2-895b-bcebc220d6a9.md
- Branch: feat/session-player-guest-plan (PR #93, base main)
- Status: part 1 done. CI was running at handoff. Waits on Cowork review.

## Done
- `api/tests/fixtures/sessions/guest_sessions.json`: 5 golden cases. `test_guest_golden_sessions` in `api/tests/test_session_compose.py` reads it.
- `web/lib/session/guest-plan.ts`: `planGuest(moves, minutes)`, `withGuestClose(items)` (Cowork change 1), types `GuestMove`, `PlannedGuestItem` (with `id`).
- `web/lib/session/guest-moves.ts`: `guestMoves(games, jobs, analyses)`. No `color` argument: jobs are user moves, evals are White's view.
- `.github/scripts/ci-changes.sh`: the golden file runs the web job.
- Docs: phase-d "Guest session (D5 guest)", D3 follow-up row (Cowork change 2), ARCHITECTURE, glossary "Guest session", design-notes.

## In progress (exact stopping point)
- None. Part 1 steps 1 to 8 done. Part 2 starts at step 9 after #93 merges.

## Decisions made
- Decisions 2 to 5 accepted as the review states. Decision 1 replaced by `withGuestClose`.
- Added case `core-reorder` to cover the `_arrange` tie.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-11-27 D5 guest part 1, 2 lines.

## Tests
- `uv run pytest -q tests/test_session_compose.py`: 36 passed.
- `npx vitest run lib/session`: 15 files, 154 passed (29 new).
- Hand edit of one expected item failed both ports. Reverted.
- web typecheck, lint, format:check: clean.

## Next step (first thing the next session does)
1. Check CI on #93. Cowork reviews `git diff main...feat/session-player-guest-plan`. Shrish merges.
2. /pickup D5 guest part 2 (`feat/session-player-guest-play`). Part 2 calls `withGuestClose` after `planGuest` in the report hook.
