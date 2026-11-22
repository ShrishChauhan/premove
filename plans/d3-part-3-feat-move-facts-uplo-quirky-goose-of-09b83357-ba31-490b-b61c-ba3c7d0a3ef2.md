# D3 part 3: pending games and the move facts upload

- Status: part 3a done (steps 0 to 8, without the POST route). Part 3b next
- Session: D3 part 3
- Task: API for pending games and the bulk upload of move facts and ADR 0014 line fields. First, the skipped D3 part 2 live check.
- Branch: `feat/move-facts-upload`
- Date: 2026-11-23

## Context
- PR #70 (D3 part 2) is merged into main (`7ab067a`). Shrish skipped its live check against real Lichess.
- The nightly sync stores `games` rows. Nothing yet tells the browser which games still need analysis. Nothing stores the results.
- ADR 0014 fixes what the upload carries: game id and ply, two engine lines (eval and PV in UCI), and the search settings. The worker rejects other settings.
- Part 4 (`feat/analyze-on-open`) builds the browser side. This part builds only the API contract it calls.
- Known bug: `game_row` stores games with no winner as draws. Aborted games (`status` `aborted` or `noStart`) have no winner, so they land as draws. They would also show up as pending games here.

## Goal
- Run the D3 part 2 live check once and record counts only.
- `GET /games/pending` lists the user's games that have no analysis, with their stored export line.
- `POST /games/{game_id}/analysis` stores the move facts and engine lines of one game, once.
- The server rebuilds position, move and clock from the stored game. The browser sends only engine results and facts.
- The sync skips aborted and unfinished games.

## Steps (in order, with file paths)

Docker column: "yes" means Postgres must run (`docker compose up -d postgres`, 512 MB limit). Quit the Claude desktop app first.

| # | Step | Docker |
|---|---|---|
| 0 | Live check (below) | yes |
| 1 | Branch | no |
| 2 | Abort fix, tests first | no (unit tests) |
| 3 | Migration and models | yes |
| 4 | `GameStore.get_many` | yes (tests) |
| 5 | Games module: tests first, then routes | yes (tests) |
| 6 | API client regeneration | no |
| 7 | Docs | no |
| 8 | Checks, push, PR, CI, /handoff | yes for pytest, then stop Docker |

### Step 0. D3 part 2 live check (on main, before branching)
Scripts live in the job tmp dir, not the repo. They print counts only, never usernames, game ids or JSON.
1. `docker compose up -d postgres`. Then `uv run alembic upgrade head` on the dev database.
2. `live_link.sql`: stop if `linked_accounts` already has any row, because `sync_all` syncs every account. Otherwise insert one `users` row (display name `live-check`) and one `linked_accounts` row: provider `lichess`, provider_user_id `shrish_chauhan`, username `Shrish_Chauhan`. Run with `docker compose exec -T postgres psql -U <POSTGRES_USER> -d premove -v ON_ERROR_STOP=1 < live_link.sql`.
3. `live_sync.py`: `asyncio.run(premove_workers.tasks.nightly_sync())` twice in one process, print both count dicts. Run with `uv run --package premove-workers python <path>`. No Valkey needed, because the task function runs directly.
4. Expected: run 1 has `new_games` between 1 and 100, `failed=0`. Run 2 has `new_games=0`, `failed=0`.
5. `live_counts.sql`: count `games` by `result`, and count stored exports whose `status` is `aborted` or `noStart`. This sizes the abort bug.
6. `live_cleanup.sql`, one transaction: delete `game_exports` rows whose key matches the dev user's `games.game_key`. Then delete the dev user. The cascade removes the account and games. `game_exports` has no FK, so it needs the explicit delete. Print remaining counts of all three tables. Expected: 0 each.
7. Record the two count dicts and the abort count in the PR body and HANDOFF.md.
8. If Lichess returns 429 or 404, stop. Record it and continue with step 1. Do not retry in a loop.

### Step 1. Branch
`git switch -c feat/move-facts-upload` from main.

### Step 2. Abort fix (own commit)
- Test first in `api/tests/test_sync_mapping.py`: lines with `status` `aborted`, `noStart`, `created`, `started` and `unknownFinish` give `None`. A `draw` and a `stalemate` with no winner still give `result="draw"`.
- Fix in `api/src/premove/importer/sync.py`, `game_row`, before the result line (now line 118): add `UNFINISHED_STATUSES` and return `None` for them.
- `sync_account` then counts them as `skipped`.
- Out of scope: the TypeScript report (`packages/chess-core` `parse.ts`) and `premove_chess.parse_game` also keep aborted games. Logged in the issues log for a later chess-core session.

### Step 3. Migration and models
- `api/src/premove/db/models.py`:
  - `Game.analyzed_at: datetime | None`. Set once when the upload is stored.
  - `Game.engine_sha256: str | None`. CHECK `(analyzed_at IS NULL) = (engine_sha256 IS NULL)`.
  - Partial index on `games (linked_account_id, played_at DESC) WHERE analyzed_at IS NULL`, for the pending query.
  - `MoveAnalysis.lines: JSONB NOT NULL`, CHECK `jsonb_typeof(lines) = 'array'`. The table is empty everywhere, so NOT NULL needs no default.
- `api/migrations/versions/<rev>_move_analysis_upload.py`: autogenerate, then hand-check CHECK constraints and the partial index. Strip CR, then `ruff format` (lessons).
- `docs/reference/schema-v1.md`: the new columns.
- `test_models_match_migration` and `test_migrations.py` (up and down) cover it.

### Step 4. `GameStore.get_many`
- `api/src/premove/importer/store.py`: add `get_many(keys) -> dict[str, str]` to the `GameStore` protocol and `PostgresGameStore`. One `SELECT ... WHERE key = ANY(...)`. R2 later does parallel gets.
- Why: the pending route reads up to 20 exports. One query instead of 20 keeps the "no N+1" rule.
- Test in `api/tests/test_game_store.py`: known keys return, unknown keys are absent.

### Step 5. Games module `api/src/premove/games/`
Per `docs/how-to/add-an-api-module.md`. Router added to `MODULE_ROUTERS` in `api/src/premove/main.py`, so `require_user` covers it.

`GET /games/pending?limit=10` (1 to 20)
- Games of the user's linked accounts with `analyzed_at IS NULL`, newest `played_at` first.
- Each item: `id` (our uuid), `color`, `played_at`, `export` (the raw export line).
- The browser parses `export` with chess-core, as the report does. It needs no Lichess call.

`POST /games/{game_id}/analysis`, using `LimitedBodyRoute` from `profile/router.py` with its own 512 KB cap.
- Body, snake_case like `/guest-upload`:
  - `search`: `nodes` (must be 10000), `multipv` (must be 2), `engine_sha256` (must equal `ENGINE_SHA256`). Anything else is 422 (ADR 0014).
  - `moves`: 1 to 300 items. Each has:
    - `ply`: 0-based, the same as chess-core `MoveFacts.ply`. Stored as `ply + 1`, because `move_analysis.ply` is 1-based.
    - `eval_after`: chess-core `Eval` shape, `{kind: "cp", cp}` or `{kind: "mate", mate}`.
    - `lines`: 1 or 2 items (1 when the position has one legal move). Each has `eval` and `pv` (1 to 20 UCI moves).
    - `facts`: `drop` (0 to 100), `error_class`, `missed_mate`, `phase`, `center`, `motifs`, and optional `clock_bucket`, `criticality`, `time_use`. Literal types copy the chess-core vocabularies.
- Checks, in order:
  - 404 when the game is not on one of the user's linked accounts. 404, not 403, so ids of other users stay hidden.
  - 200 with `stored: false` when `analyzed_at` is already set. A retry is safe.
  - 422 when a ply is out of range, repeated, or is the opponent's move.
- The server parses the stored line with `premove_chess.parse_game`. For each uploaded move it takes `fen_before` (cut to EPD), `uci`, the clock after the move and `time_spent_cs`.
- Row mapping to `move_analysis`:
  - `classification` = `error_class`. `best_move_uci` = first move of line 1. `eval_cp` or `mate` comes from `eval_after`. `lines` = the lines as sent.
  - `tags`: one string per fact, for example `phase:endgame`, `center:open`, `clock:under-30s`, `criticality:critical`, `time:rushed-critical`, `motif:hangs-piece` and `missed-mate`.
  - `drop` is not stored. It follows from line 1 and `eval_after`.
- One transaction: bulk insert the rows, then set `analyzed_at` and `engine_sha256`. Answer 201 `{game_id, stored: true, moves}`.
- `ENGINE_SHA256` lives in `games/router.py`. It is the sha256 of `web/public/engine/stockfish-19-lite-single.js`, the file `premove_ml.think_lines` also hashes.

### Step 6. API client
`uv run python -m premove.openapi_export packages/api-client/openapi.json`, then `npm run generate -w @premove/api-client`, then `npm run typecheck -w @premove/web`.

### Step 7. Docs
See "Docs" below.

### Step 8. Finish
- Checks under "Done means". Then `docker compose stop`.
- Push `feat/move-facts-upload`, open the PR with the live check counts, confirm CI is green.
- Run /handoff before merge review.

## Files to create or change
- `api/src/premove/importer/sync.py` (abort fix)
- `api/src/premove/importer/store.py` (`get_many`)
- `api/src/premove/db/models.py`, `api/migrations/versions/<rev>_move_analysis_upload.py`
- `api/src/premove/games/__init__.py`, `api/src/premove/games/router.py` (new)
- `api/src/premove/main.py` (one router line)
- `api/pyproject.toml` (`premove-chess` dependency, see Decision 1), `uv.lock`
- `api/Dockerfile`: add `COPY packages/chess-core-py/src packages/chess-core-py/src` before the second `uv sync`. Today it copies only `api/src`, so the image build would fail. CI's image build checks it.
- `workers/Dockerfile`: the same line. The worker installs `premove-api`, so it pulls `premove-chess` too.
- `api/tests/test_sync_mapping.py`, `api/tests/test_game_store.py`, `api/tests/test_games.py` (new), `api/tests/test_schema_games.py`
- `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts` (generated)
- Docs listed below

## Tests (written first for chess logic)
`api/tests/test_games.py`, DB tests with `sign_in` and httpx `ASGITransport`. The fixture game is a short real export line in the test file.
- Pending: lists only own games without analysis, newest first. Respects `limit`. Another user's games are absent. Unsigned call is 401.
- Upload happy path: rows match the server parse (EPD, UCI, clock, ply + 1), tags and lines stored, `analyzed_at` set. The game leaves the pending list.
- Upload twice: second answer 200 `stored: false`, row count unchanged.
- Upload to another user's game: 404. Unknown uuid: 404.
- Wrong `nodes`, `multipv` or `engine_sha256`: 422.
- Opponent's ply, out-of-range ply, repeated ply: 422, nothing stored.
- Body over the cap: 413. No `Content-Length`: 411.
- `ENGINE_SHA256` equals the sha256 of the web engine file. The test reads the file, so the two cannot drift.
- `test_sync_mapping.py`: unfinished statuses skip. Real draws stay draws.
- `test_game_store.py`: `get_many`.
- `test_schema_games.py`: the `analyzed_at` and `engine_sha256` CHECK.

## Done means (each check has a command and its expected result)
- Live check: run 2 prints `new_games=0` and `failed=0`. Cleanup prints 0 for `users` live-check rows, `linked_accounts` and `games`.
- `uv run pytest -q --tb=short --basetemp <job tmp>/pt`: all pass, about 220 tests.
- `uv run mypy`, `uv run ruff check`, `uv run ruff format --check`: clean.
- `uv run alembic upgrade head`, then `downgrade -1`, then `upgrade head` on the test DB: no error.
- `git diff --exit-code -- packages/api-client` after regeneration: exit 0.
- `npm run typecheck -w @premove/web`: passes.
- `pre-commit run --all-files` after staging new files: all pass.
- CI on the PR: all jobs green.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Docstrings on every new function and route. Route `summary` and `description` feed the API client.
- `docs/reference/schema-v1.md`: new `games` columns, `move_analysis.lines`, tag strings, the 0-based upload ply against the 1-based stored ply.
- `docs/product/phase-d-decisions.md`: "D3 part 3 done" line.
- `ARCHITECTURE.md`: the `games` module.
- `docs/explanation/decisions/0014-ml-models-run-on-the-server.md`: one line under "Data path" naming the route.
- `docs/reference/glossary.md`: "pending game", if missing.
- `docs/process/issues-log.md`: the chess-core aborted-game gap.

## Decisions for Shrish (plain language: options, recommendation, why)
1. How the server gets position, move and clock per ply.
   - A: the API depends on `premove-chess` (our workspace package, already used by `ml`) and replays the stored game. Recommended. The server trusts the browser only for engine output, which ADR 0014 already accepts. The rows match the Python port that the fixtures check.
   - B: the browser sends EPD, UCI and clock too. No new API dependency, but the server stores what the client claims.
2. Where analysis state lives.
   - A: `analyzed_at` and `engine_sha256` columns on `games`. Recommended. One partial index answers "pending". The engine hash lets a later engine upgrade find old rows.
   - B: "pending" means "no `move_analysis` rows". No migration on `games`, but a game with no user moves left would stay pending forever.
3. Upload unit.
   - A: one game per request. Recommended. Each request is small and safe to retry. A failure loses one game, not a batch.
   - B: many games per request. Fewer calls, but one bad game fails the batch.
4. Abort fix in this PR as its own commit (recommended), or a separate PR. It is about 15 lines with tests. Without it, aborted games show as pending.
5. Size. Estimate: about 230 lines of code and docs plus about 220 lines of tests. Generated client files excluded. If the diff passes 500, split the upload route into part 3b.

## Risks and things out of scope
- The live check calls real Lichess once per run with a public username. It stops if `linked_accounts` holds any other row.
- The engine file hash ties the API to one Stockfish build. A new engine file fails the hash test, which is on purpose. The fix updates the constant.
- The server trusts the browser's engine evals and facts. Abuse only harms the uploader's own training data.
- `parse_game` runs python-chess on each upload: about 1 ms per game. Fine at this scale.
- Out of scope: the browser analysis and upload (part 4), the ML scoring job, the chess-core aborted-game fix, the TypeScript `Line` gaining a PV (part 4).

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `premove-chess` added to `api/pyproject.toml` (Decision 1 A). It is our workspace package. It brings python-chess (GPL-3.0), already in `uv.lock` through `ml`. Reason: replay the stored game on the server. Server use does not distribute the code, so GPL adds no obligation. No new third-party package enters the lockfile.
- No new service. No new top-level folder. `api/src/premove/games/` is a module inside `api`.

## Review (Cowork, 2026-11-23)

Verdict: approved with changes. Checklist items 1 to 7, 9, 10 and 11 pass. Item 8 (size) fails as planned: the estimate is about 450 lines before migration and Dockerfiles, and D3 part 2 came in at twice its estimate. The live check, the abort fix and the ADR 0014 contract are sound.

### Required changes
1. Split now, not at 500 lines.
   - This PR, part 3a (`feat/move-facts-upload`): step 0 live check, step 2 abort fix, step 3 migration and models, step 4 `get_many`, and `GET /games/pending` with its tests. No `premove-chess` dependency and no Dockerfile change yet.
   - Next PR, part 3b (`feat/move-facts-upload-post`): `POST /games/{game_id}/analysis`, the `premove-chess` dependency, both Dockerfile lines and the engine hash.
   - Update the D3 split table in `phase-d-decisions.md` to five parts.
2. Engine hash source (for part 3b, decided now). `web/public/engine/*` is gitignored and copied from `node_modules` by `web/scripts/copy-engine.mjs`. The CI `python` job may not have it. The hash test must not depend on an ignored file or skip silently. Plan 3b either hashes the file inside `node_modules` after `npm ci` in that job, or commits the expected hash in one shared file that both the copy script and the API read. Check how `premove_ml.think_lines` finds the file and reuse that path.
3. Design note. D3 part 2 decision 1 kept `premove-chess` out of the API. Part 3b reverses that for uploads. Add a "(Nov 23)" line to `design-notes.md` in 3b with the reason: the server replays the stored game, so it trusts the browser only for engine output.

### Decisions
1. Accepted A: the API depends on `premove-chess` and replays the stored game (part 3b).
2. Accepted A: `analyzed_at` and `engine_sha256` on `games`, with a partial index.
3. Accepted A: one game per upload request.
4. Accepted: the abort fix lands in this PR as its own commit.
5. Replaced by required change 1: split into 3a and 3b now.
