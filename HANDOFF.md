# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-05
- Task: Chess.com onboarding part 2, PR 2a (parser and rating map). Plan: `plans/pasted-content-id-6552-pickup-kind-parasol-of-bb987887-862d-40ca-9043-48740acb8e5d.md`.
- Branch: feat/chesscom-parse. PR #133 open, CI green.
- Status: PR 2a done. Waits for Cowork diff review and merge. 2b and 2c not started.

## Done
- `packages/chess-core/src/chesscom.ts`: `parseChesscomGame`, with `readMovetext`, `readClock`, `playMoves`. Exported from `src/index.ts`.
- `packages/chess-core-py/src/premove_chess/chesscom.py`: `parse_chesscom_game` via `chess.pgn`. Exported from `__init__.py`.
- Fixtures `packages/chess-core/fixtures/chesscom/games.json` and `expected.json`: 12 synthetic cases. Both suites read them.
- `test_fixture_coverage.py`: new `test_python_tests_run_every_chesscom_case`.
- `api/src/premove/sessions/rating_map.py`: `lichess_scale`, `pairs`. Data `chesscom_ratings.json` (ChessGoals, July 2026). Not wired yet.
- `chesscom-design.md`: section 2 records Cowork's Dec 5 re-test. Section 6 names the source and the daily choice.
- Checked: a missing clock gives undefined clock tags. Router stores NULL `clock_ms`/`think_ms`. Planner reads clocks only via tags.

## In progress (exact stopping point)
- None. Plan PR 2a steps 1 to 11 done. Step 2 used Cowork's re-test.

## Decisions made
- Shrish approved Decisions 1 to 6 as recommended.
- Daily games drop their `%clk` comments, so no clock data leaks into `clock_ms`.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-05 chesscom-parse, 3 lines. One open for Cowork (first-move increment).
- `docs/design/` and `Claude outputs/` stay untracked on disk. Not this task's files.

## Tests
- `npm run test -w packages/chess-core -- --run`: 205 passed. typecheck, lint, format:check clean.
- `pytest packages/chess-core-py/tests api/tests/test_rating_map.py`: 277 passed. ruff, mypy clean.
- `uv build` in api: wheel lists `premove/sessions/chesscom_ratings.json`. CI on #133: all green.

## Next step (first thing the next session does)
1. Shrish merges #133 with tools/merge-pr.ps1 after Cowork review.
2. Build PR 2b `feat/chesscom-link-api` from main (plan steps 2b 1 to 15).
3. For 2c: the browser asks for the plan before any Chess.com fetch. Test a 429 plan makes no Chess.com request.
4. For 2c: the fetcher stops inside an archive at `max` and fetches no further archive. Keep it in the test.
