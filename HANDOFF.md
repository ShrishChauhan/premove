# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-23
- Task: D3 part 3a, plan plans/d3-part-3-feat-move-facts-uplo-quirky-goose-of-09b83357-ba31-490b-b61c-ba3c7d0a3ef2.md
- Branch: feat/move-facts-upload (PR #71, CI green)
- Status: done. Waiting for Cowork diff review.

## Done
- Live check of D3 part 2: run 1 `new_games=100 failed=0`, run 2 `new_games=0 failed=0`. 46 win, 50 loss, 4 draw. 0 aborted. Cleanup left 0 rows.
- `importer/sync.py`: `UNFINISHED_STATUSES`. `game_row` returns None for them (own commit).
- Migration `6cdcaddb0e03`: `games.analyzed_at`, `games.engine_sha256`, CHECK `ck_games_analysis_complete`, index `ix_games_pending`, `move_analysis.lines` JSONB with `ck_move_analysis_lines_array`.
- `importer/store.py`: `GameStore.get_many`, `PostgresGameStore.get_many`.
- New module `api/src/premove/games/router.py`: `GET /games/pending` (`list_pending`, limit 1 to 20, default 10). In `MODULE_ROUTERS`.
- API client regenerated. Docs: schema-v1, phase-d (five parts), ARCHITECTURE, glossary, design-notes.

## In progress (exact stopping point)
- None. Part 3b not started.

## Decisions made
- Cowork accepted decisions 1 to 4 (A each). Split into 3a and 3b replaces decision 5.

## Open problems / failing tests
- No failing tests.
- Issues this session: docs/process/issues-log.md, 2026-11-23 Session D3 part 3a, 4 lines.
- Size: 385 changed lines without the generated client.

## Tests
- `uv run pytest -q`: 222 passed (19 new). Postgres in Docker, now stopped.
- mypy, ruff check, ruff format: clean. pre-commit --all-files: all pass.
- `npm run typecheck -w @premove/web`: passes. Client regeneration leaves no diff.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/move-facts-upload`. Shrish merges #71 with Squash and merge.
2. D3 part 3b (`feat/move-facts-upload-post`): `POST /games/{game_id}/analysis`, `premove-chess` dependency, both Dockerfile lines.
3. 3b plan must settle the engine hash source (review change 2) and add the design-notes line (review change 3).
