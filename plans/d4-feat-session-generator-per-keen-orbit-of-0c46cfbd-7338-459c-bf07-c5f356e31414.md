# Plan: D4 session generator (three parts)

- Status: approved with changes (Cowork, 2026-11-24). Part 1 built
- Session: D4 part 1 of 3 (this plan also sketches parts 2 and 3)
- Task: Rule-based session generator. Part 1 brings the E1 puzzle table into Postgres.
- Branch: feat/session-generator (part 1). Later: feat/session-generator-rules, feat/session-generator-job
- Date: 2026-11-23

## Context
- D3 is done (#73). The Next.js 16.4.6 chore is #74. D4 is next per docs/product/phase-d-decisions.md.
- The E1 puzzle table exists only on the laptop: `ml/data/puzzles/puzzle_table.parquet`, 6,157,341 rows, about 279 MB. It is not committed and not on Kaggle. No doc says how it reaches Postgres. The E1 plan left the load to D4.
- Postgres has `items`, `sessions` (ordered `item_ids uuid[]`), `attempts` and `skill_mastery`. There is no puzzle table, no item kind and no item rating. `api/src/premove/sessions/` and `api/src/premove/planner/` hold only a docstring.
- `web/e2e/setup.spec.ts` failed once in CI on #74 with an empty status. Cause: Playwright filled and clicked before `SetupForm` hydrated. The click then sent a native form submit, so no React handler set the status. Typed values can also be lost when React hydrates the controlled inputs.
- D4 is well over 400 lines. It splits into three PRs.

## Settled here: how the puzzle table reaches Postgres
1. `ml` writes a filtered catalog file: `ml/data/puzzles/puzzle_catalog.csv.gz`. One DuckDB COPY from `puzzle_table.parquet`. Filter: `rating_deviation <= 80`, `popularity >= 90`, `nb_plays >= 500`. Today that keeps 1,680,481 rows. Columns: `puzzle_id, fen, moves, rating, rating_deviation, popularity, nb_plays, themes`. Moves and themes are written as Postgres array literals. Opening tags are dropped (the planner does not use them).
2. A new table `lichess_puzzles` holds the catalog. Primary key `puzzle_id`. Index on `rating`, GIN index on `themes`. It stays in the raw Lichess form (FEN before the opponent's move). The planner converts a puzzle to an `items` row only when it picks it.
3. An API command loads the file: `uv run --package premove-api python -m premove.puzzles.load <file> [--sample N]`. It streams the CSV (stdlib `gzip` and `csv`) into Postgres with asyncpg `COPY`. It copies into a temporary table, then upserts by `puzzle_id` in one transaction. A rerun is safe, a failed load leaves the old rows, and rows missing from a newer file stay (Cowork review).
4. Local dev loads `--sample 50000` (rows picked by a stable hash of `puzzle_id`). This keeps the laptop disk and the 512 MB Postgres limit safe. The full load runs once at deploy (Phase F): copy the file to the VM, run the same command.
- Why this path: no new dependency in the API. DuckDB stays in `ml`. A gzip CSV is the plain format `COPY` reads fastest. The puzzle file is a build input, like model weights. It never goes in git.

## Goal
- Part 1 (this session): fix the setup e2e race. Add `lichess_puzzles`, the `ml` catalog export, and the API load command with tests.
- Part 2: the pure rule planner and the golden session JSON for a fixture user.
- Part 3: item columns, the database read and write layer, and the nightly precompute Taskiq job.

## Steps (in order, with file paths). Part 1
1. Branch `feat/session-generator` from main (after #74 merges). No Docker.
2. Commit 1, setup e2e fix. No Docker to write it. Running Playwright locally needs Docker (Postgres for the API), so leave the run to CI.
   - `web/app/setup/setup-form.tsx`: `const hydrated = useSyncExternalStore(noChange, () => true, () => false)`. The Save button gets `disabled={saving || !hydrated}`. Before hydration a click does nothing, so no native submit can leak values into the URL.
   - `web/e2e/setup.spec.ts`: `save()` starts with `await expect(page.getByRole("button", { name: "Save" })).toBeEnabled()`, before any `fill`.
   - Run `npm run typecheck`, `npm run lint`, `npm run format:check`, `npx vitest run` in `web/`.
3. Tests first for the catalog export (no Docker): `ml/tests/test_puzzle_catalog.py`. It builds a tiny `puzzle_table.parquet` in `tmp_path` with DuckDB, runs `export`, and checks the filter, the column order, the array literals and an empty themes list (`{}`).
4. `ml/src/premove_ml/puzzle_catalog.py`: `export(table, out, min_popularity=90, min_plays=500, max_deviation=80) -> int`. Writes `<out>.part`, checks the row count, renames. `main()` as in `puzzle_table.py`. Pass `COMMENT ''` per the DuckDB lesson.
5. Run the export once on the laptop (no Docker): `uv run --package premove-ml python -m premove_ml.puzzle_catalog`. Print the row count and file size only.
6. Migration (Docker for the DB test): `api/migrations/versions/<rev>_lichess_puzzles.py`, written by hand with `op.create_table`. Model `LichessPuzzle` in `api/src/premove/db/models.py`. Columns: `puzzle_id text PK`, `fen text`, `moves text[]` (at least 2), `rating int`, `rating_deviation int`, `popularity int`, `nb_plays int`, `themes text[]`. Strip CR and ruff format.
7. Tests first for the load command (Docker: Postgres up): `api/tests/test_puzzle_load.py` with fixture `api/tests/fixtures/puzzles/catalog_sample.csv` (20 rows written by the export from a hand-made parquet, never copied from Lichess data by hand). Checks: row count, arrays round-trip, a rerun keeps the count, a changed rating updates the row, missing rows stay, `--sample` keeps the same rows each run, a bad row aborts and keeps the old rows.
8. `api/src/premove/puzzles/__init__.py` and `api/src/premove/puzzles/load.py`: `load(conn, path, sample: int | None) -> int` plus `main()`. Reads `.csv` or `.csv.gz`. Uses `DATABASE_URL` from settings. No new env variable.
9. Local check (Docker): `docker compose up -d postgres`, `alembic upgrade head`, load with `--sample 50000`, print `count(*)` and a rating histogram in 5 buckets. Then `docker compose stop`.
10. Docs step (below). Run `pytest -q --tb=short` for `api` and `ml` (api needs Docker), `mypy`, `ruff`.
11. Push `feat/session-generator`, open the PR, confirm CI is green, run /handoff.

## Parts 2 and 3 (sketch, each gets its own plan)
- Part 2 `feat/session-generator-rules` (no Docker). Pure functions in `api/src/premove/sessions/`:
  - `candidates.py`: item candidates from move-fact rows. Better move (own mistakes), which move is the blunder, anything here (quiet best move), conversion miss (winning to draw or loss, draw to loss, via `premove_chess.win_chance`).
  - `difficulty.py`: user rating estimate from the median Lichess rating in the last 20 games. Adjust with an Elo-style update over the last 20 attempts. Target puzzle rating for 85 % success is the estimate minus 300.
  - `compose.py`: mix rule. 1 warm-up from the last game, core 4 to 6 (10 minutes) or 2 to 3 (5 minutes), 1 close the user solved before. Fallbacks to easy puzzles when a source is empty. Alternate formats. Theme map from our tags to Lichess themes.
  - Tests first. Golden test: `api/tests/fixtures/sessions/fixture_user_input.json` gives `expected_session.json`. Seeded choice, so the output is stable.
- Part 3 `feat/session-generator-job` (Docker for DB tests):
  - Migration: `items.kind`, `items.rating` (nullable), `items.puzzle_id` (nullable, unique, FK to `lichess_puzzles`). Role stays the position in `sessions.item_ids`.
  - `api/src/premove/sessions/store.py`: read the planner inputs in a fixed number of queries, write items and the `sessions` row. Idempotent on `(user_id, scheduled_for)`.
  - Task `premove.precompute_sessions` in `workers/src/premove_workers/tasks.py`, cron `0 3 * * *` (one hour after the 02:00 nightly sync). It builds tomorrow, in each user's timezone, for every user with a `training_settings` row.
  - Tests: precompute test with the rollback `db` and `savepoints` pattern from `api/tests/test_sync.py`. A second run creates nothing. Worker schedule test with `InMemoryBroker`.

## Files to create or change (part 1)
- Change: `web/app/setup/setup-form.tsx`, `web/e2e/setup.spec.ts`
- Create: `ml/src/premove_ml/puzzle_catalog.py`, `ml/tests/test_puzzle_catalog.py`
- Create: `api/migrations/versions/<rev>_lichess_puzzles.py`, `api/src/premove/puzzles/__init__.py`, `api/src/premove/puzzles/load.py`, `api/tests/test_puzzle_load.py`, `api/tests/fixtures/puzzles/catalog_sample.csv`
- Change: `api/src/premove/db/models.py`, `docs/reference/schema-v1.md`, `ml/README.md`, `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md` (new `puzzles` module)
- Estimate: about 330 changed lines.

## Tests (written first for chess logic)
- `ml/tests/test_puzzle_catalog.py`: filter, columns, array literals, empty themes, row-count check.
- `api/tests/test_puzzle_load.py`: load, rerun, sample stability, bad row rollback.
- `web/e2e/setup.spec.ts`: waits for the enabled Save button. Runs in CI.

## Done means (each check has a command and its expected result)
- `uv run pytest ml/tests/test_puzzle_catalog.py -q --tb=short --basetemp <job tmp>`: all pass.
- `uv run pytest api/tests/test_puzzle_load.py -q --tb=short` (Docker Postgres up): all pass.
- `uv run mypy ml/src ml/tests` and the api mypy target: no errors. `ruff check` and `ruff format --check`: clean.
- `npm run typecheck`, `npm run lint`, `npm run format:check`, `npx vitest run` in `web/`: pass.
- Local load with `--sample 50000`: `SELECT count(*) FROM lichess_puzzles` returns 50000.
- CI on the PR is green, Playwright included.

## Docs
- `docs/reference/schema-v1.md`: the `lichess_puzzles` table.
- `ml/README.md`: the catalog export command, filter and output path.
- `docs/product/phase-d-decisions.md`: a "Puzzle catalog" paragraph with the settled path, and the three D4 parts.
- `ARCHITECTURE.md`: `api/src/premove/puzzles`.
- Docstrings on `export`, `load` and `main`.

## Steps that need Docker
- Part 1: steps 6 to 10 (migration test, load tests, local load). Local Playwright also needs it, but CI runs it.
- Part 2: none.
- Part 3: the store and precompute tests. Worker schedule tests do not.
- Quit the Claude desktop app before `docker compose up`. Stop containers when done.

## Decisions for Shrish
1. Puzzle path. A (recommended): filtered gzip CSV from `ml`, loaded by an API command with `COPY`. B: load all 6.16 M rows. C: DuckDB in the API reads the parquet straight into Postgres. A adds no dependency and keeps the database small on the free VM.
2. Filter. Recommended: deviation at most 80, popularity at least 90, at least 500 plays (1,680,481 rows, about 500 MB in Postgres with indexes). Looser: popularity at least 80, at least 100 plays (2,983,749 rows).
3. Stretch item (open question in phase-d-decisions). Recommended: one stretch item at about 50 % success in 10-minute sessions only, placed mid-core, never last. Sessions still end on a win.
4. User rating start. Recommended: the median Lichess game rating from the last 20 games, no offset. Attempts correct it within a week.
5. Split. Recommended: three parts as above, each one PR under about 400 lines.

## Risks and things out of scope
- The catalog file is on one laptop. The export command rebuilds it from `puzzle_table.parquet`. `puzzles.parquet` is not on Kaggle. `premove_ml.puzzles` rebuilds it from the Lichess download (ml/README.md).
- Game ratings and puzzle ratings differ. The attempt correction handles it, but the first days may feel easy or hard.
- `ruff format` and Alembic CRLF issues: write the migration by hand, strip CR.
- Out of scope: the session player (D5), web push (D6), the guest browser session builder, R2.

## New dependencies, services or top-level folders
- None. The API uses stdlib `gzip` and `csv` and asyncpg `COPY`. `ml` already has DuckDB. `api/src/premove/puzzles/` is a module inside the existing package.

## Review (Cowork, 2026-11-24)

Verdict: approved with changes. Checklist items 1 to 11 pass. The puzzle path adds no dependency and keeps the database small. The hydration fix both cures the flaky test and stops values leaking into the URL. The three-part split fits the 400-line guide.

### Required changes
1. Load by upsert, not truncate. Part 3 adds `items.puzzle_id` as a foreign key to `lichess_puzzles`. After that, `TRUNCATE` fails or cascades into users' items, and the deploy reload would break. Build it right now:
   - `COPY` into a temporary table.
   - Then `INSERT ... ON CONFLICT (puzzle_id) DO UPDATE` into `lichess_puzzles`, in one transaction.
   - Rows missing from a newer file stay. Lichess rarely removes puzzles, and deleting would need a "not referenced" check that part 3 can add if needed.
   - Tests: a rerun keeps the count, a changed rating in the file updates the row, and a bad row aborts with the old rows kept.
2. Fix the Risks line. The SSD was replaced on Nov 20, so drop "with a faulty SSD". `puzzles.parquet` is not on Kaggle. It is rebuilt from the Lichess download by `premove_ml.puzzles` (ml/README.md).
3. Record decision 3 (the stretch item) in `phase-d-decisions.md`, where it is listed as an open question for the D4 review. One line in the same paragraph.

### Decisions
1. Accepted A: a filtered gzip CSV from `ml`, loaded by an API command with `COPY`.
2. Accepted: deviation at most 80, popularity at least 90, at least 500 plays.
3. Accepted: one stretch item at about 50 % success, 10-minute sessions only, mid-core, never last.
4. Accepted: start from the median Lichess game rating of the last 20 games. Attempts correct it.
5. Accepted: three parts, each one PR.
