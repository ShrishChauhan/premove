# Plan: D4 part 3, session store and nightly precompute job

- Status: draft
- Session: D4 part 3 of 3
- Task: Item columns, game ratings, the store that fills `PlannerInput` and saves sessions, the nightly Taskiq job.
- Branch: feat/session-generator-job (from main, after #77 merged as 64a1c44)
- Date: 2026-11-23

## Context
- Part 2 (#77) gave the pure planner `compose(inputs, minutes, seed)` in `api/src/premove/sessions/`. Nothing fills `PlannerInput` or saves the output yet.
- `games` has no rating. `PlannerInput.game_ratings` has no source. The raw export line in `game_exports.body` holds `players.<color>.rating`, the owner's rating before the game.
- `items` lacks `kind`, `rating`, `puzzle_id` and an origin ply.
- Candidates sort by `(game_id, ply)`, oldest first. Without a filter, the planner offers the same old mistake every night.
- Ruff check: `.pre-commit-config.yaml` pins `rev: v0.17.1`. `pyproject.toml` pins `ruff==0.17.1`. They match, so the planned first commit is not needed. No change.

## Settled here: where game ratings come from
- New column `games.rating smallint NULL`: the account owner's Lichess rating before the game, from `players.<color>.rating`.
- `importer/sync.py` `game_row` reads it. A missing or non-integer value stores NULL. Provisional ratings are kept. The median over 20 games damps them.
- The migration backfills existing rows in SQL from `game_exports.body::jsonb -> 'players' -> color ->> 'rating'`. Rows whose body is gone stay NULL.
- Why: one column, filled where the line is already parsed. The precompute job never parses export JSON. That JSON moves to R2 at deploy, so reading it nightly would break. A Lichess user API call per user each night adds rate-limit risk and a network failure mode.
- `game_ratings` mixes speeds, as `rating_estimate` already documents (blitz and rapid count the same).

## Goal
- Users with a `training_settings` row get tomorrow's session (their local date) built at 03:00 UTC. A rerun creates nothing new.

## Steps (in order, with file paths)
1. Branch `feat/session-generator-job` from main. No Docker.
2. Tests first for the rating parse (no Docker): `api/tests/test_sync_mapping.py`. Cases: white owner rating, black owner rating, missing rating gives None, a string rating gives None.
3. `api/src/premove/importer/sync.py`: `GameRow.rating: int | None`, `_owner_rating(players, color)`, `_game_values` writes `rating`. Run `pytest api/tests/test_sync_mapping.py`.
4. Migration (Docker for its test): `api/migrations/versions/<rev>_session_items.py`, written by hand. Strip CR, ruff format.
   - `games.rating smallint NULL`, check `rating BETWEEN 0 AND 4000`. Backfill `UPDATE games g SET rating = (e.body::jsonb -> 'players' -> g.color ->> 'rating')::int FROM game_exports e WHERE e.key = g.game_key AND jsonb_typeof(e.body::jsonb -> 'players' -> g.color -> 'rating') = 'number'`.
   - `items.kind text NOT NULL`, check `kind IN ('better_move','which_blunder','anything_here','conversion','puzzle')`. The table is empty in every environment, so no default is needed. `review` is a role in a session, not a stored kind.
   - `items.rating smallint NULL`, `items.puzzle_id text NULL UNIQUE` FK to `lichess_puzzles` (no cascade), `items.origin_ply smallint NULL`.
   - Checks: `(source = 'lichess_puzzle') = (puzzle_id IS NOT NULL)`, `(source = 'lichess_puzzle') = (rating IS NOT NULL)`, `(source = 'user_game') = (origin_ply IS NOT NULL)`, `(kind = 'puzzle') = (source = 'lichess_puzzle')`.
   - Downgrade drops the columns and checks.
   - Models in `api/src/premove/db/models.py`. Extend `api/tests/test_schema_training.py` and `test_schema_games.py`: each new check rejects a bad row. `test_migrations.py` already runs upgrade and downgrade.
5. Tests first for the store (Docker): `api/tests/test_session_store.py`, rollback `db` fixture. Builder helpers insert a user, account, games with ratings, `move_analysis` rows, puzzles.
   - `load_inputs` returns game ratings newest first, at most 20, NULLs skipped.
   - Moves: only the owner's plies, from the newest 20 analyzed games. `eval_before` is the previous row's eval. A white ply 1 is skipped (no eval before it).
   - Moves already used as an item in any of the user's sessions are left out.
   - Rated attempts: attempts on items with a rating, newest 20.
   - Solved: one row per item with a correct attempt, `last_solved_at` the newest correct attempt.
   - `used_puzzle_ids`: puzzle ids of items in the user's sessions.
   - Puzzle pool: near each target, used puzzles left out, themed puzzles included.
   - `save_session` writes items and the `sessions` row. The same puzzle in two users' sessions shares one `items` row. A reused close item keeps its id.
6. `api/src/premove/sessions/store.py`:
   - `load_inputs(conn, user_id) -> PlannerInput`. Fixed query count: ratings, moves (window `lag()` over the game, then filter to owner plies), rated attempts, solved items, used ids (puzzle ids and `(origin_game_id, origin_ply)` pairs in one query), puzzle pool. Six queries.
   - Puzzle pool: compute `rating_estimate` and the four targets as `compose` does (warm-up, core, stretch, close). One `UNION ALL` statement: per target, the 30 nearest above, the 30 nearest below, and 20 with any focus theme within 100. Uses the `rating` btree and the `themes` GIN index. Pool at most 320 rows.
   - To keep the targets in one place, add `targets(estimate) -> tuple[float, ...]` to `compose.py` and use it in both. Covered by an extra case in `test_session_compose.py`.
   - `save_session(conn, user_id, day, planned) -> UUID | None`. Puzzle items: `INSERT ... ON CONFLICT (puzzle_id) DO NOTHING`, then select ids. Own-game items: insert with `kind`, `origin_game_id`, `origin_ply`. Close items with `item_id` are reused. Session: `INSERT ... ON CONFLICT (user_id, scheduled_for) DO NOTHING RETURNING id`. On a conflict it raises `SessionExists` so the caller's transaction rolls back the new items.
7. Tests first for precompute (Docker): `api/tests/test_session_precompute.py`, `db` plus the `savepoints` helper from `test_sync.py`.
   - Two users in UTC and `Pacific/Kiritimati` (UTC+14) get sessions for their own tomorrow.
   - A user without `training_settings` gets none.
   - A second run creates no session and no item.
   - A user with no moves and no puzzles is counted as `empty`, with no row.
   - One user's failure (forced) rolls back only that user.
   - Pure cases (no Docker): `local_tomorrow(now, tz)` and `session_seed(user_id, day)` are stable.
8. `api/src/premove/sessions/precompute.py`: `precompute_all(connect, now_fn) -> PrecomputeSummary(users, built, skipped, empty, failed)`. One query lists users with settings, timezone and session minutes, and no session for their local tomorrow. Then one transaction per user, as in `sync_all`. Seed: first 8 bytes of SHA-256 of `"{user_id}:{day}"`. Logs hold counts and user ids only.
9. Worker (no Docker): `PRECOMPUTE_SESSIONS = "premove.precompute_sessions"` in `api/src/premove/jobs/names.py`. `precompute_sessions()` in `workers/src/premove_workers/tasks.py`, cron `0 3 * * *`, registered in `register`. `workers/tests/test_tasks.py`: three tasks registered, the cron label reads `0 3 * * *`.
10. Exports in `api/src/premove/sessions/__init__.py`. Docs step (below).
11. Checks: `uv run pytest api/tests workers/tests -q --tb=short` (Docker Postgres up), `uv run mypy` for api and workers, `ruff check`, `ruff format --check`. Then `docker compose stop`.
12. Local smoke (Docker): `alembic upgrade head`, then `uv run --package premove-workers python -c "import asyncio; from premove_workers.tasks import precompute_sessions; print(asyncio.run(precompute_sessions()))"`. Needs the 50,000-puzzle sample and a linked account with settings. Print counts only.
13. Push `feat/session-generator-job`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `api/migrations/versions/<rev>_session_items.py`, `api/src/premove/sessions/store.py`, `api/src/premove/sessions/precompute.py`, `api/tests/test_session_store.py`, `api/tests/test_session_precompute.py`
- Change: `api/src/premove/db/models.py`, `api/src/premove/importer/sync.py`, `api/src/premove/sessions/compose.py`, `api/src/premove/sessions/__init__.py`, `api/src/premove/jobs/names.py`, `workers/src/premove_workers/tasks.py`
- Change tests: `api/tests/test_sync_mapping.py`, `api/tests/test_schema_training.py`, `api/tests/test_schema_games.py`, `api/tests/test_session_compose.py`, `workers/tests/test_tasks.py`
- Change docs: `docs/reference/schema-v1.md`, `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md`, `docs/reference/glossary.md` (precompute)
- Estimate: about 800 changed lines. See decision 1.

## Tests (written first for chess logic)
- Pure, no Docker: `test_sync_mapping.py` (rating parse), `test_session_compose.py` (`targets`), `test_session_precompute.py` pure cases, `workers/tests/test_tasks.py`.
- Docker: `test_schema_*` checks, `test_migrations.py`, `test_session_store.py`, `test_session_precompute.py` DB cases.

## Done means (each check has a command and its expected result)
- `uv run pytest api/tests workers/tests -q --tb=short` with Docker Postgres up: all pass.
- `uv run pytest api/tests/test_session_*.py -q`: the 58 part 2 tests still pass.
- mypy for api and workers: no errors. `ruff check` and `ruff format --check`: clean.
- Local smoke: summary shows `built >= 1`. A second call shows `built = 0`.
- CI on the PR is green.

## Docs
- `docs/reference/schema-v1.md`: `games.rating`, the four `items` columns and their checks.
- `docs/product/phase-d-decisions.md`: "Game ratings" (the settled path above) and "Precompute" (03:00 UTC, local tomorrow, used-move filter, pool size).
- `ARCHITECTURE.md`: `sessions/store.py`, `sessions/precompute.py`, the third worker task.
- `docs/reference/glossary.md`: "precompute".
- Docstrings on every public function.

## Steps that need Docker
- Steps 4, 5, 6 (tests), 7 and 8 (DB tests), 11 and 12.
- No Docker: steps 1 to 3, 9, 10, and the pure tests.
- Quit the Claude desktop app before `docker compose up -d postgres`. Valkey is not needed: the smoke test calls the task function directly. Stop containers when done.

## Decisions for Shrish
1. Split. A (recommended): two PRs. 3a `feat/session-generator-store`: steps 2 to 6 (ratings, migration, store), about 500 lines. 3b `feat/session-generator-job`: steps 7 to 9 and docs, about 300 lines. B: one PR on `feat/session-generator-job`, about 800 lines. A follows the 400-line guide more closely. Last time you chose one PR at 1,250 lines.
2. Used own-game moves. Recommended: never offer a move again once it became an item. The close item still brings solved ones back. Missed ones wait for later spaced review work. Without a filter, the oldest mistake repeats every night.
3. Game rating speeds. Recommended: all speeds, as `rating_estimate` already assumes. Alternative: the user's most played speed only. That needs more code and few users mix speeds much.
4. Build window. Recommended: only local tomorrow, per the sketch. A user who finishes setup in the day gets the first session the next morning. Building today on demand belongs to D5.

## Risks and things out of scope
- `items.kind NOT NULL` with no default assumes `items` is empty. It is: nothing writes items before this task. The migration fails loudly if not.
- A puzzle item is shared by every user who gets that puzzle. Attempts stay per user, so this is safe.
- Session role is the position in `item_ids`. A short fallback session moves the stretch item. D5 can add a `roles` array if the player needs it.
- At 03:00 UTC some zones (UTC-10 and beyond) are still on the previous day. Their "tomorrow" is the UTC date. That is correct.
- Out of scope: the session player (D5), weekly plans (`plan_id` stays NULL), the `missed` status update, web push (D6), the guest session builder.

## New dependencies, services or top-level folders
- None. The store uses SQLAlchemy Core like `importer/sync.py`. `zoneinfo` and `hashlib` are stdlib. The job runs on the existing worker and scheduler.

## Review (Cowork, 2026-11-24)

Verdict: approved with changes. Checklist items 1 to 11 pass with the split in decision 1. `games.rating` filled at sync time is the right source: no JSON parsing at night, no Lichess calls, and it survives the R2 move. One transaction per user, a fixed query count and a stable seed match the D3 patterns.

### Required changes
1. `eval_before` comes from the engine line, not `lag()`. `move_analysis` holds only the user's own plies, because the upload sends only the user's moves. `lag()` over those rows returns the user's previous move, two plies back, not the position before this move. Part 2 settled the source: the eval before the move is `lines[0].eval`, the best line in the position before the move. Use it, and drop the "white ply 1 is skipped" rule. Add a store test where two consecutive owner plies have different evals, and check `eval_before` equals that row's `lines[0].eval`.
2. Store the roles. Add `sessions.item_roles text[] NOT NULL`, with a check that its length equals `cardinality(item_ids)` and each value is one of `warm_up`, `core`, `stretch`, `close`. The planner already returns roles. A short fallback session moves the stretch item, and D5 needs to know which item is the warm-up, the stretch and the close. One column now avoids a D5 migration.
3. Used own-game moves, decision 2. Apply the rule accepted below in `load_inputs`, still in the same single "used ids" query, and test both halves.

### Decisions
1. Accepted A: two PRs. 3a `feat/session-generator-store` (steps 2 to 6, with changes 1 to 3). 3b `feat/session-generator-job` (steps 7 to 9 and docs).
2. Changed by Cowork, recommended: leave a move out if it became an item in a session scheduled in the last 14 days, or if the user ever solved that item. Missed sessions do not burn the user's best material, and a move comes back after 14 days if it was never solved. "Never again" would throw away items the user never saw.
3. Accepted: all speeds.
4. Accepted: build local tomorrow only.
