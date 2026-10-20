# Session 5b: schema v1 game tables

- Status: in progress (Cowork Review change 1 applied, Decisions 1 to 5 accepted)
- Session: 5b (row 5b in docs/phase-b-decisions.md)
- Task: `games`, `move_analysis`, `eval_cache`, `items` with constraint tests
- Branch: feat/schema-v1-games
- Date: 2026-10-20

## Handoff summary
- Session 5a merged to main as PR #5 (`00aeea0`). Tree is clean on main.
- Alembic, CI Postgres, DB fixtures and 3 account tables exist. 26 tests pass.
- Open: local `.env` needs `TEST_DATABASE_URL` and POSTGRES_* (Shrish re-copies `.env.example`), plus `createdb premove_test`.
- Cowork note from 5a: store a shared game's PGN in R2 once, keyed by provider and game id.
- Next step: Session 5b, the four game tables.

## Context
Row 5 of Phase B was split into 5a, 5b, 5c. 5a built the tooling and the account tables. This session adds the tables that hold imported games and their analysis: `games`, `move_analysis`, `eval_cache`, `items`. The tooling, naming convention, fixtures and CI steps from 5a are reused as they are. Only models, one migration, tests and docs change.

## Goal
- `uv run alembic upgrade head` adds `games`, `move_analysis`, `eval_cache`, `items` on top of the 5a revision. `downgrade base` removes all 7 tables.
- Constraint tests prove each rule in the database.
- CI stays green with the existing migrate step and DB tests.

## Steps (in order, with file paths)
1. Create `feat/schema-v1-games` from main.
2. Precondition: `docker compose up -d --wait`. Confirm `uv run pytest -q --tb=short` gives 26 passed on main. If DB tests fail on `.env`, stop and ask Shrish to re-copy `.env.example` and run `createdb` (HANDOFF next step 1).
3. Write the tests first: `api/tests/test_schema_games.py` (see Tests). Update `api/tests/test_migrations.py`: rename `ACCOUNT_TABLES` to `TABLES` and add the 4 new names. Run `uv run pytest -q --tb=short` and confirm the new tests fail because the tables do not exist.
4. `api/src/premove/db/models.py`: add `Game`, `MoveAnalysis`, `EvalCache`, `Item` (design below). Reuse `uuidv7_pk()`, `created_at()` and the naming convention. Arrays use `sqlalchemy.dialects.postgresql.ARRAY(Text)`.
5. `uv run alembic upgrade head` on the dev DB, then `uv run alembic revision --autogenerate -m "schema v1 games"`. Review by hand: `down_revision = "3d6f8f3388e2"`, every CHECK, every FK `ondelete`, the `'{}'` array defaults, and the drop order in `downgrade()`.
6. Run `uv run pytest -q --tb=short` until all pass.
7. `docs/schema-v1.md`: add the 4 tables and the eval conventions (white's view, eval after the move, `mate = 0` after a mating move). `docs/issues-log.md`: log the browser-sent eval risk as open (Cowork note).
8. `docs/phase-b-decisions.md`: update the `games`, `move_analysis`, `items` rows to match the accepted Decisions. Log the Decisions in `docs/design-notes.md`.
9. Run every Done check locally. Commit.
10. Push `feat/schema-v1-games`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Table design (built this session)
`id` columns: `uuid PRIMARY KEY DEFAULT uuidv7()`. Times: `timestamptz`. Every table has `created_at timestamptz NOT NULL DEFAULT now()`. Integers are `integer`.

UCI pattern below means `~ '^[a-h][1-8][a-h][1-8][qrbn]?$'` (for example `e2e4`, `e7e8q`).

| Table | Columns | Constraints |
|---|---|---|
| games | id, linked_account_id FK linked_accounts ON DELETE CASCADE, provider_game_id text, played_at timestamptz, speed text, color text, result text, pgn_key text, created_at | UNIQUE (linked_account_id, provider_game_id). CHECK speed IN ('ultra_bullet','bullet','blitz','rapid','classical','correspondence'). CHECK color IN ('white','black'). CHECK result IN ('win','loss','draw') |
| move_analysis | game_id FK games ON DELETE CASCADE, ply integer, epd text, move_uci text, best_move_uci text, eval_cp integer NULL, mate integer NULL, clock_ms integer NULL, think_ms integer NULL, classification text, tags text[] DEFAULT '{}', created_at | PRIMARY KEY (game_id, ply). CHECK ply >= 1. CHECK exactly one of eval_cp, mate is set. CHECK move_uci and best_move_uci match the UCI pattern. CHECK classification IN ('good','inaccuracy','mistake','blunder'). CHECK clock_ms >= 0 and think_ms >= 0 |
| eval_cache | epd text PRIMARY KEY, depth integer, eval_cp integer NULL, mate integer NULL, best_move_uci text, source text, created_at | CHECK depth >= 1. CHECK exactly one of eval_cp, mate is set. CHECK best_move_uci matches the UCI pattern. CHECK source IN ('lichess','stockfish') |
| items | id, source text, epd text, solution_uci text[], themes text[] DEFAULT '{}', origin_game_id FK games ON DELETE CASCADE NULL, created_at | CHECK source IN ('user_game','lichess_puzzle'). CHECK (source = 'user_game') = (origin_game_id IS NOT NULL). CHECK solution is one or more UCI moves (`array_to_string(solution_uci, ' ')` matches a space-separated UCI line). Index on origin_game_id |

Notes in plain language:
- Games belong to a linked account, so deleting a user removes games, analysis and game items through the cascade chain.
- `pgn_key` is the R2 object key. The importer builds it from provider and game id, so two accounts that share a game point at one file (Cowork note from 5a).
- `speed` uses our own names, not Lichess spellings. Chess.com maps onto the same list in phase 2.
- `result` and `color` are from the account owner's view (Decision 2).
- Evals are in centipawns from White's view, as in the Lichess eval DB. `mate` is moves to mate, negative when Black mates. After a mating move, `mate = 0` and `eval_cp` is NULL (Review change 1).
- A `move_analysis` row holds the eval after the played move (Decision 1). The eval before it is the previous row's eval. `best_move_uci` is the engine's best move in `epd`, the position before the move.
- `eval_cache` holds the eval of `epd` itself. `source = 'stockfish'` means our browser engine.
- `items.origin_game_id` gets an index. Deleting a game must find its items without a full scan. `games.linked_account_id` and `move_analysis.game_id` are already the first column of a unique key, so they need no extra index.
- `tags` and `themes` have no CHECK. Their vocabulary is not fixed yet.

## Files to create or change
- Create: `api/tests/test_schema_games.py`, `api/migrations/versions/<rev>_schema_v1_games.py`
- Change: `api/src/premove/db/models.py`, `api/tests/test_migrations.py`
- Change: `docs/schema-v1.md`, `docs/phase-b-decisions.md`, `docs/design-notes.md`
- Estimate: about 600 changed lines. About 170 are the generated migration and about 280 are tests. Hand-written code is about 90 lines (Decision 4).

## Tests (written first)
`api/tests/test_schema_games.py`. Helpers `insert_game`, `insert_move`, `insert_eval`, `insert_item` take overrides, like `insert_auth_token` in `test_schema_accounts.py`. Each insert that breaks a rule expects `IntegrityError` matching the constraint name.

games
- `test_game_unique_per_account_and_game_id`
- `test_two_accounts_can_store_the_same_game`
- `test_game_speed_rejects_unknown`
- `test_game_color_rejects_unknown`
- `test_game_result_rejects_unknown`

move_analysis
- `test_move_analysis_accepts_promotion_move` (`e7e8q` inserts)
- `test_move_analysis_accepts_checkmate_final_move` (`mate = 0`, `eval_cp` NULL inserts. Review change 1)
- `test_move_analysis_ply_unique_per_game`
- `test_move_analysis_ply_starts_at_one`
- `test_move_analysis_needs_exactly_one_score` (parametrized: both set, neither set)
- `test_move_analysis_moves_must_be_uci` (parametrized: `move_uci`, `best_move_uci` set to `e4`)
- `test_move_analysis_classification_rejects_unknown`
- `test_move_analysis_times_not_negative` (parametrized: `clock_ms`, `think_ms`)
- `test_move_analysis_tags_default_to_empty`

eval_cache
- `test_eval_cache_epd_is_unique`
- `test_eval_cache_needs_exactly_one_score` (parametrized)
- `test_eval_cache_source_rejects_unknown`
- `test_eval_cache_depth_must_be_positive`

items
- `test_item_source_rejects_unknown`
- `test_item_origin_matches_source` (parametrized: user game without origin, puzzle with origin)
- `test_item_solution_must_be_uci_line` (parametrized: empty array, `["e4"]`)

cascade
- `test_deleting_user_deletes_games_analysis_and_items`

`api/tests/test_migrations.py`: the round trip now expects 7 tables plus `alembic_version`. `test_models_match_migration` covers the new models unchanged.

## Done means (each check has a command and its expected result)
- `docker compose up -d --wait`: postgres and valkey healthy.
- `uv run alembic upgrade head`: exit 0. `docker compose exec postgres psql -U <user> -d premove -c '\dt'` lists the 7 tables plus `alembic_version`.
- `uv run alembic downgrade 3d6f8f3388e2`: exit 0. `\dt` lists only the 3 account tables plus `alembic_version`.
- `uv run alembic downgrade base`: exit 0. `\dt` lists only `alembic_version`.
- `uv run pytest -q --tb=short`: 26 old plus 28 new tests pass, 0 skipped.
- `uv run mypy`: no errors. `uvx pre-commit run --all-files`: passes.
- CI on the PR: `secrets`, `lint`, `python`, `docker` green.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **What eval a `move_analysis` row stores.** (a) The eval after the played move. (b) The eval of `epd`, before the move. **Recommend (a).** Lichess analysis works this way. With (b), the last move of a game has no "after" eval, so a final blunder cannot be classified.
2. **Whose view `result` uses.** (a) The account owner's: `win`, `loss`, `draw`. (b) The raw game result: `white`, `black`, `draw`. **Recommend (a).** Each account gets its own row, and every report asks "did I win". `color` keeps the raw side.
3. **`items.solution_uci` as an array.** The doc names one column. Lichess puzzles have multi-move solutions. **Recommend `text[]`**, one UCI move per element, at least one. A single text column would need parsing.
4. **Diff size.** About 600 lines, over the 400 guideline. Most of it is the generated migration and tests, as in 5a. (a) Accept. (b) Split into two PRs (`games` plus `move_analysis`, then `eval_cache` plus `items`). **Recommend (a).** Cowork accepted the same shape for 5a, and hand-written code is about 90 lines.
5. **Columns not in the doc.** Player ratings on `games` and a Lichess puzzle id on `items` will be needed later. **Recommend leaving them out now.** Adding a nullable column is a one-line migration, and the guardrail forbids code for later needs.

## Risks and things out of scope
- Out of scope: `plans`, `sessions`, `attempts`, `skill_mastery`, `events` (5c). Any importer, endpoint or repository code. R2 upload. Indexes for queries that do not exist yet, such as games by `played_at`.
- `eval_cache` with `source = 'stockfish'` will hold evals sent by browsers. A client could send a false eval. The API session that writes to it must validate or limit this. The schema cannot.
- Regex CHECKs: autogenerate copies the text as written. The test file proves each pattern accepts and rejects the right moves.
- `ARRAY(Text)` defaults: `compare_metadata` does not compare server defaults. `test_move_analysis_tags_default_to_empty` covers the default instead.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None

## Review (Cowork, 2026-10-20)
- Verdict: approve with changes
- Checklist: scope matches row 5b, no new dependencies, the cascade chain keeps account deletion complete, tests first. Size about 600 lines, mostly generated migration and tests, same shape as 5a: accepted.

Required changes:
1. Checkmate on the last move. After a mating move the position has no centipawn eval. Store it as `mate = 0` with `eval_cp` NULL, which the "exactly one score" CHECK already allows. Do not add any CHECK that rejects `mate = 0`. Add `test_move_analysis_accepts_checkmate_final_move` and write the `mate = 0` convention in docs/schema-v1.md.

Notes (no change needed):
- Accept all five Decisions as recommended. Decision 1 is right: the eval after each move is what classifies a final blunder.
- Every column not marked NULL in the table design is NOT NULL. `Mapped[str]` already gives that, so keep it that way.
- The items solution CHECK can be one regex on the joined string: `^[a-h][1-8][a-h][1-8][qrbn]?( [a-h][1-8][a-h][1-8][qrbn]?)*$`. An empty array becomes an empty string and fails it.
- For the importer later: skip aborted and unfinished Lichess games, so `result` stays win, loss or draw. Ply 1 has no previous row, so its "before" eval comes from the start position.
- The browser-sent eval risk in `eval_cache` is real. Log it in docs/issues-log.md as open for the session that writes to the table.
