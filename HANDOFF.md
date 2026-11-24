# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-24
- Task: D4 part 3a-1, planner focus and game rating parse. Plan plans/d4-part-3a-feat-session-genera-effervescent-jellyfish-of-2bb883f0-f346-4cb2-86fe-a54c26b16920.md
- Branch: feat/session-planner-focus (PR #79)
- Status: 3a-1 done. CI was pending at handoff. Waiting for Cowork diff review.

## Done
- Docs commit: `coach-and-scale-design.md`, roadmap Phase D and Phase G, phase-d session table, `architecture-stack-and-costs.md` drops "Precompute" (Cowork change 3).
- `api/src/premove/importer/sync.py`: `GameRow.rating`, `_owner_rating`, `RATING_MIN`/`RATING_MAX` (0 to 4000). `_game_values` does not write it yet.
- `sessions/types.py`: `Focus`, `PlannerInput.focus`. `themes.py`: `FOCUS_THEMES`, `puzzle_themes(moves, focus)`.
- `sessions/compose.py`: `Targets`, `targets(estimate)`. Focus source takes own-game slots first, and fills first when puzzles run out.
- Tests: `test_sync_mapping.py`, `test_session_compose.py`, `test_session_candidates.py`, `session_builders.py` (`GAME_C`, `WHITE_POSITIONS`, `conversion_rows`).
- Docs: phase-d "Planner focus" and "Game ratings", glossary "Focus", design-notes.

## In progress (exact stopping point)
- None for 3a-1. 3a-2 not started.

## Decisions made
- Decision 1: option B, two PRs. Decisions 2 and 3 accepted.
- Out-of-range rating reads as None, so the 3a-2 check never fails an insert.

## Open problems / failing tests
- No failing tests. 200 DB tests errored locally only because Postgres was down (connection refused).
- Issues: docs/process/issues-log.md, 2026-11-24 D4 part 3a-1, 4 lines.

## Tests
- Pure API tests: 129 passed (sessions, sync mapping and others). No Docker.
- `uv run mypy` (root), ruff check, ruff format --check: clean.

## Next step (first thing the next session does)
1. Confirm CI on #79 is green. Cowork reviews `git diff main...feat/session-planner-focus`. Shrish merges.
2. D4 part 3a-2 on `feat/session-generator-store`: plan steps 7 to 13 (migration, models, store, `_game_values` writes `rating`).
3. 3a-2 must apply Cowork changes 1 (eval point of view, Black owner store test) and 2 (filter by `user_id`).
