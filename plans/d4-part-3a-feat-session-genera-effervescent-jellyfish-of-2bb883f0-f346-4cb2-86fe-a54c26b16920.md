# Plan: D4 part 3a, session store and planner focus

- Status: in progress. 3a-1 done (steps 1 to 6, 10, 11 for focus), PR #79. 3a-2 starts at step 7
- Session: D4 part 3a (of 3a and 3b)
- Task: `games.rating`, item and session columns, the store that fills `PlannerInput` and saves a session, a nullable `focus` input to the planner. No precompute job.
- Branch: feat/session-generator-store (from main at a8821ac)
- Date: 2026-11-24

## Context
- `docs/product/coach-and-scale-design.md` (accepted Nov 24) replaces the D4 part 3 sketch. The 03:00 batch is dropped. 3b builds the session on open (`GET /sessions/today`).
- Kept from the Cowork review of `plans/d4-part-3-feat-session-generat-abstract-fern-of-622c1b30-...md`:
  - `games.rating` filled at sync time, backfilled from `game_exports` in the migration.
  - `eval_before` from `move_analysis.lines[0].eval`, not `lag()`.
  - `sessions.item_roles text[]`.
  - Used-move rule: leave a move out if its item sat in a session in the last 14 days, or the user ever solved that item.
  - All speeds count for the rating. One transaction per caller, fixed query count, no Lichess calls.
- Dropped from that plan: `precompute.py`, the worker task, the cron, `local_tomorrow`, the "precompute" glossary entry. 3b owns the trigger.
- The store takes the session date `day` as an argument. 3b passes the user's local today.

## Goal
- `load_inputs(conn, user_id, day)` returns a `PlannerInput` in six queries. `save_session(conn, user_id, day, items)` stores the planned session with its roles.
- `compose` accepts an optional focus. With no focus, the golden session is unchanged.

## Focus input (new in this plan)
- `types.py`: `type Focus = Literal["conversion", "better_move", "which_blunder", "anything_here"]`. Same names as the own-game kinds, so one name per thing.
- `PlannerInput.focus: Focus | None = None`. The store leaves it None: no table holds a focus yet. The focus check-in adds `user_focus` later.
- `themes.py`: `FOCUS_THEMES: dict[Focus, tuple[str, ...]]`, Lichess themes per focus. Proposal: conversion to `advantage`, `crushing`. Better move to `hangingPiece`, `fork`, `pin`. Which blunder to `defensiveMove`. Anything here to `quietMove`.
- `themes.py`: `puzzle_themes(moves, focus)`. Returns `FOCUS_THEMES[focus]` with a focus, else `focus_themes(moves)`. Both `compose` and the store call it, so the pool and the pick agree.
- `compose.py` with a focus:
  - The focus source takes own-game core slots first, up to `OWN_GAME_MAX`. The other sources fill what is left in the usual round order.
  - Core and stretch puzzles prefer the focus themes. `pick_puzzle` already falls back to any puzzle in the window.
  - Warm-up and close do not change. The session still starts and ends on a likely win.
- At 10 minutes with 3 or more focus moves, 3 of 4 regular core items come from the focus, and the puzzle prefers its themes. That is "most core items" from the design.

## Steps (in order, with file paths)
1. No Docker. `git checkout -b feat/session-generator-store` from main. The uncommitted docs carry over.
2. No Docker. First commit, docs only:
   - `docs/product/coach-and-scale-design.md` (new) and `docs/product/design-notes.md` (one line, as is).
   - `plans/d4-part-3-feat-session-generat-abstract-fern-of-...md`, the reviewed sketch this plan replaces. Plans are tracked in git.
   - `docs/product/roadmap.md` Phase D: replace "Nightly sync and session precompute" with "Browser import on open; sessions built on open and prewarmed before the cue". Add bullets for the coach gateway, position chat, concept cards and focus check-in, in the design's order. Add "Phase G: Sandbox" after Phase F with a pointer to the design doc.
   - `docs/product/phase-d-decisions.md` session table: D4 row says build on open, not the nightly job. Add rows in design order: D4 part 3a, D4 part 3b, D3 follow-up (`feat/browser-import`), then D5, coach gateway, position chat, concept cards, D6 (with prewarm), focus check-in, D7, D8. Mark "Precompute" and "Nightly sync" as replaced by the design doc. Mark decision 4 ("No LLM in Phase D") as changed in part.
   - Run Vale on the changed docs. Commit "Docs: coach and scale design, roadmap and session table".
3. No Docker. Tests first for the rating parse in `api/tests/test_sync_mapping.py`: white owner rating, black owner rating, missing rating gives None, a string rating gives None, a bool gives None.
4. No Docker. `api/src/premove/importer/sync.py`: `GameRow.rating: int | None`, `_owner_rating(players, color)`, `_game_values` writes `rating`. Run `uv run pytest api/tests/test_sync_mapping.py -q`.
5. No Docker. Tests first for focus in `api/tests/test_session_compose.py`:
   - No focus: the golden fixture still matches `expected_session.json`.
   - Focus `conversion` with 4 conversion misses at 10 minutes: 3 own-game core items, all `conversion`.
   - Focus with too few focus moves: other sources fill the rest.
   - Focus puzzles: a pool with and without `quietMove` picks the `quietMove` one for focus `anything_here`.
   - Warm-up and close are the same with and without focus.
   - `targets(estimate)` returns warm-up, core, stretch and close targets that match what `compose` uses.
   - `api/tests/test_session_difficulty.py` or a themes test: `puzzle_themes` with and without focus.
6. No Docker. `types.py` (`Focus`, `PlannerInput.focus`), `themes.py` (`FOCUS_THEMES`, `puzzle_themes`), `compose.py` (`targets`, focus order in `own_items`, focus themes). Run `uv run pytest api/tests/test_session_*.py -q`.
7. Docker for its tests. Migration `api/migrations/versions/<rev>_session_store.py`, written by hand. Strip CR, ruff format.
   - `games.rating smallint NULL`, check `rating BETWEEN 0 AND 4000`. Backfill from `game_exports.body::jsonb -> 'players' -> g.color ->> 'rating'` where `jsonb_typeof` is `number`.
   - `items.kind text NOT NULL`, check `kind IN ('better_move','which_blunder','anything_here','conversion','puzzle')`. `review` is never stored: the close item reuses a row.
   - `items.rating smallint NULL`, `items.puzzle_id text NULL UNIQUE` FK to `lichess_puzzles` (no cascade), `items.origin_ply smallint NULL`.
   - Item checks: `(source = 'lichess_puzzle') = (puzzle_id IS NOT NULL)`, the same for `rating`, `(source = 'user_game') = (origin_ply IS NOT NULL)`, `(kind = 'puzzle') = (source = 'lichess_puzzle')`.
   - Partial unique index on `items (origin_game_id, origin_ply, kind)` where `source = 'user_game'`. Two sessions offering the same move share one row, as puzzles do.
   - `sessions.item_roles text[] NOT NULL`. Checks: `cardinality(item_roles) = cardinality(item_ids)` and `item_roles <@ ARRAY['warm_up','core','stretch','close']`.
   - Downgrade drops all of it.
   - Models in `api/src/premove/db/models.py`.
   - Tests: `api/tests/test_schema_training.py` (each item and session check rejects a bad row, `insert_session` gains `item_roles`), `api/tests/test_schema_games.py` (rating range). `test_migrations.py` already runs upgrade and downgrade. Add one backfill test there or in `test_schema_games.py`.
8. Docker. Tests first for the store, `api/tests/test_session_store.py`, rollback `db` fixture. Helpers insert a user, account, games with ratings, `move_analysis` rows, puzzles, sessions and attempts.
   - Game ratings: newest first, at most 20, NULLs skipped.
   - Moves: newest 20 analyzed games. `eval_before` equals `lines[0].eval` for two consecutive owner plies with different evals. Cp and mate both parse.
   - Used moves: an item in a session 13 days before `day` is left out. One 15 days before comes back. A solved item stays out at any age. A move used by another user does not count.
   - Rated attempts: attempts on items with a rating, newest 20.
   - Solved: one row per item with a correct attempt, `last_solved_at` the newest correct attempt.
   - `used_puzzle_ids`: puzzle ids from all of the user's sessions.
   - Pool: near each target, used puzzles left out, themed puzzles included, at most 320 rows.
   - `focus` is None.
   - `save_session`: items and the `sessions` row with `item_roles` in play order. Two users with the same puzzle share one item row. The close item keeps its id. A second save for the same day raises `SessionExists` and the caller's rollback removes the new items.
   - End to end: `compose(load_inputs(...))` then `save_session`, then a second `load_inputs` leaves the used moves out.
9. Docker. `api/src/premove/sessions/store.py`:
   - `load_inputs(conn, user_id, day) -> PlannerInput`. Six queries: ratings, moves (owner plies, `lines -> 0 -> 'eval'`), rated attempts, solved items, used ids (puzzle ids and the 14-day or solved `(origin_game_id, origin_ply)` pairs, one query over `unnest(item_ids)`), puzzle pool.
   - Pool: `rating_estimate`, then `targets`, then one `UNION ALL`: per target the 30 nearest above, 30 nearest below, and 20 with any `puzzle_themes` theme within 100. Uses the `rating` btree and `themes` GIN index.
   - `save_session(conn, user_id, day, items) -> UUID`. Puzzle items: `INSERT ... ON CONFLICT (puzzle_id) DO NOTHING`, then select ids. Own-game items: the same against the partial unique index. Close items with `item_id` are reused. Session: `INSERT ... ON CONFLICT (user_id, scheduled_for) DO NOTHING RETURNING id`. No row raises `SessionExists`. 3b catches it and reads the first build's row.
   - SQLAlchemy Core, as in `importer/sync.py`. Docstrings on every public function.
10. No Docker. Exports in `api/src/premove/sessions/__init__.py`: `Focus`, `load_inputs`, `save_session`, `SessionExists`.
11. No Docker. Docs step (below).
12. Docker. Checks: `uv run pytest api/tests -q --tb=short --basetemp <job tmp>`, `uv run mypy` for api, `ruff check`, `ruff format --check`. Then `docker compose stop`.
13. Docker. Local smoke: `alembic upgrade head`, then a short script in the job tmp dir. It runs `load_inputs`, `compose` and `save_session` for the linked dev user in one transaction, prints item kinds and roles only, then rolls back. Needs the 50,000-puzzle sample.
14. Push `feat/session-generator-store`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `api/migrations/versions/<rev>_session_store.py`, `api/src/premove/sessions/store.py`, `api/tests/test_session_store.py`.
- Change: `api/src/premove/db/models.py`, `api/src/premove/importer/sync.py`, `api/src/premove/sessions/types.py`, `themes.py`, `compose.py`, `__init__.py`.
- Change tests: `api/tests/test_sync_mapping.py`, `test_schema_training.py`, `test_schema_games.py`, `test_session_compose.py`, `session_builders.py` (focus and lines helpers).
- Docs (first commit): `docs/product/coach-and-scale-design.md`, `design-notes.md`, `roadmap.md`, `phase-d-decisions.md`, the old part 3 plan file.
- Docs (step 11): `docs/reference/schema-v1.md`, `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md`, `docs/reference/glossary.md` (focus).
- Estimate: about 100 lines in the docs commit, about 750 lines of code and tests. See decision 1.

## Tests (written first for chess logic)
- Pure, no Docker: `test_sync_mapping.py` (rating parse), `test_session_compose.py` (focus, `targets`, golden unchanged), the `puzzle_themes` case.
- Docker: `test_schema_training.py`, `test_schema_games.py`, `test_migrations.py`, `test_session_store.py`.

## Done means (each check has a command and its expected result)
- `uv run pytest api/tests/test_session_*.py -q` without Docker: the 58 part 2 tests and the new pure tests pass. `test_session_store.py` is skipped or needs Docker.
- `uv run pytest api/tests -q --tb=short` with Docker Postgres up: all pass.
- `uv run mypy` for api: no errors. `ruff check` and `ruff format --check`: clean.
- Local smoke prints a session with a warm-up, core items and a close, then rolls back.
- CI on the PR is green.

## Docs (what this change updates)
- `docs/reference/schema-v1.md`: `games.rating`, the `items` columns, checks and the partial unique index, `sessions.item_roles`.
- `docs/product/phase-d-decisions.md`: "Game ratings" (sync time, backfill, all speeds), "Session store" (six queries, pool size, used-move rule, `SessionExists`), "Planner focus" (the map and the slot rule). Mark D4 part 3a done.
- `ARCHITECTURE.md`: `sessions/store.py`.
- `docs/reference/glossary.md`: "focus" (the agreed training focus, one per week).
- Docstrings on every public function.

## Steps that need Docker
- Docker: steps 7 (schema and migration tests), 8 and 9 (store tests), 12 and 13.
- No Docker: steps 1 to 6, 10 and 11. The pure tests run without it.
- Quit the Claude desktop app before `docker compose up -d postgres`. Valkey is not needed. Stop containers when done.

## Decisions for Shrish (plain language: options, recommendation, why)
1. PR size. A (recommended): one PR as you scoped it, about 850 lines in four commits (docs, ratings, focus, schema and store). The docs commit and the focus commit read on their own. B: split the focus into its own PR before the store, about 150 and 700 lines. A keeps the branch you named. B fits the 400-line guide better.
2. Focus values. Recommended: the four own-game kinds, with the Lichess theme map above. They are what the planner can already find in games, and the check-in can propose them from the same counts. Endgame or time focus waits for the check-in, which needs move-phase and clock rules.
3. Same own-game move in two sessions. Recommended: share one `items` row through the partial unique index. Attempts then add up per move, which the solved rule and the 14-day rule need. Without it, a move that returns after 14 days gets a new row and loses its history.

## Risks and things out of scope
- `items.kind NOT NULL` and `sessions.item_roles NOT NULL` have no default. Both tables are empty: nothing writes them yet. The migration fails loudly if not.
- The focus theme map is a chess judgement. The transfer check (D7) measures it later.
- The store does not run in a request yet. 3b adds `GET /sessions/today`, the cache and invalidation.
- Out of scope: `GET /sessions/today`, the cache, invalidation, prewarm, browser import, `user_focus`, the session player, `missed` status, the precompute job (dropped).

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. The store uses SQLAlchemy Core like `importer/sync.py`.

## Review (Cowork, 2026-11-24)

Verdict: approved with changes. Checklist items 1 to 11 pass, with the split in decision 1. The plan follows the accepted design: no precompute, the store takes `day`, `item_roles`, `eval_before` from the line, and the 14-day rule. The focus input is small, pure and leaves the golden session unchanged.

### Required changes
1. Eval point of view. `eval_before` now comes from `lines[0].eval` and `eval_after` from `move_analysis`. Both must use the same point of view, or every drop and conversion check flips for one colour. Add a store test with a Black owner move: the `MoveRow` evals must give the same `mover_drop` and `is_conversion_miss` result as a hand-checked case.
2. Shared rows, per-user history. Puzzle items, and now own-game items through the partial unique index, are shared rows. Every "solved", "used" and "rated attempt" query must filter attempts and sessions by `user_id`. Add a test: another user's correct attempt on a shared puzzle item does not make it solved, used or rated for this user.
3. Docs commit, one more file. The design doc replaces "Precompute" in `docs/product/architecture-stack-and-costs.md`. Update its "Precompute" principle and the Valkey cache line ("tomorrow's precomputed session") to match section 5.2 of the design.

### Decisions
1. PR size. Recommended: B, two PRs. 3a-1 `feat/session-planner-focus`: the docs commit, ratings parse and the focus input, all pure with no Docker, about 250 lines. 3a-2 `feat/session-generator-store`: migration, models and the store, about 600 lines. The store is the riskiest code so far, and a smaller diff gets a better review. Shrish chooses.
2. Accepted: the four own-game kinds as focus values, with the theme map as a first guess. D7 measures it.
3. Accepted: one shared `items` row per own-game move, through the partial unique index.
