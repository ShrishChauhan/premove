# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-23
- Task: D4 part 1, puzzle catalog in Postgres. Plan plans/d4-feat-session-generator-per-keen-orbit-of-0c46cfbd-7338-459c-bf07-c5f356e31414.md
- Branch: feat/session-generator (PR #76)
- Status: part 1 done. Waiting for CI and Cowork diff review.

## Done
- `web/app/setup/setup-form.tsx`: Save disabled until hydrated. `web/e2e/setup.spec.ts`: `save()` waits for an enabled Save.
- `ml/src/premove_ml/puzzle_catalog.py`: `export()` writes `ml/data/puzzles/puzzle_catalog.csv.gz`. Real run: 1,680,481 rows, 89 MB.
- `api/migrations/versions/b7d2e41c9a05_lichess_puzzles.py` and `LichessPuzzle` in `api/src/premove/db/models.py`.
- `api/src/premove/puzzles/load.py`: `load(conn, path, sample)` COPY into temp table, upsert by `puzzle_id`. `main()` CLI.
- Fixture `api/tests/fixtures/puzzles/catalog_sample.csv` (20 synthetic rows, made by `export`).
- Dev DB holds a 50,000 sample (33 MB). Docs: schema-v1, ml README, phase-d-decisions, ARCHITECTURE, design-notes.

## In progress (exact stopping point)
- None. CI on #76 was pending at handoff.

## Decisions made
- Cowork decisions 1 to 5 accepted as recommended. Required changes 1 to 3 applied (upsert, risks line, stretch item recorded).

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-11-23 D4 part 1, 4 lines.
- PR is about 620 changed lines without the plan file, above the 400 guide.

## Tests
- `pytest` api and workers with Docker Postgres: 254 passed. `test_puzzle_load.py`: 10 passed.
- `pytest ml/tests/test_puzzle_catalog.py`: 5 passed. mypy (both targets), ruff check and format: clean.
- web vitest 108 passed. typecheck, lint, format:check pass. Playwright runs in CI only.

## Next step (first thing the next session does)
1. Confirm CI on #76 is green, e2e included. Cowork reviews `git diff main...feat/session-generator`. Shrish merges with Squash and merge.
2. D4 part 2 (feat/session-generator-rules): plan the pure rule planner and golden session, per the plan sketch.
