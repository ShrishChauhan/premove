# D3 part 3b: move facts upload route

- Status: done
- Session: D3 part 3b
- Task: `POST /games/{game_id}/analysis`, the `premove-chess` API dependency, both Dockerfile lines and the engine hash. Also: `GET /games/pending` skips a game whose export is missing.
- Branch: `feat/move-facts-upload-post`
- Date: 2026-11-23
- Parent plan: `plans/d3-part-3-feat-move-facts-uplo-quirky-goose-of-09b83357-ba31-490b-b61c-ba3c7d0a3ef2.md` (Step 5 POST spec, Cowork review changes 2 and 3)

## Context
- Part 3a is merged (`8ed201c`, #71). `games.analyzed_at`, `games.engine_sha256` and `move_analysis.lines` exist. No migration is needed here.
- The parent plan's Step 5 fixes the POST contract. This plan copies it and settles the two open points from the review.
- `GET /games/pending` indexes `exports[game.game_key]`. A missing export raises `KeyError` and fails the whole list with 500. One bad row should not block the other games.

## Goal
- `POST /games/{game_id}/analysis` stores the move facts and engine lines of one game, once.
- The server replays the stored export with `premove_chess.parse_game`. It takes position, move and clock from the replay. It trusts the browser only for engine output and facts.
- The engine hash has one committed source. CI checks it in two jobs, with no gitignored file and no silent skip.
- `GET /games/pending` leaves out a game whose export is missing and logs a warning. The other games still return.

## Engine hash source (review change 2, settled)
How `premove_ml.think_lines` finds the file: `ENGINE_JS = REPO_ROOT / "node_modules" / "stockfish" / "bin" / "stockfish-19-lite-single.js"`, hashed by `_file_sha256`. `copy-engine.mjs` resolves the same npm file with `require.resolve("stockfish")`. Both read the npm package file, never `web/public/engine/`.

Chosen design: one committed file, checked from both sides.
1. New committed file `web/lib/engine/engine.json`: `{"file": "stockfish-19-lite-single.js", "sha256": "<hex>"}`. It sits next to `worker-engine.ts`, so part 4 imports it to send `engine_sha256`.
2. `web/scripts/copy-engine.mjs` hashes the npm source file (`join(binDir, file)`, the same bytes `think_lines` hashes). It exits 1 when the hash differs from `engine.json`. `predev` and `prebuild` run it, so the CI `web` and `e2e` jobs and the web image build all check npm against the committed file.
3. `api/src/premove/games/router.py` holds `ENGINE_SHA256` as a constant. The API image never reads `web/`.
4. `api/tests/test_games.py` reads `web/lib/engine/engine.json` (committed, always present) and asserts it equals `ENGINE_SHA256`. The CI `python` job runs it with no `npm ci`.

Chain: npm file, checked by the copy script, equals `engine.json`, checked by the API test, equals `ENGINE_SHA256`. A Stockfish upgrade fails the copy script first. The fix updates `engine.json` and the constant in one commit.

The hex value comes from `node_modules/stockfish/bin/stockfish-19-lite-single.js` after `npm ci`. It must match the `engine_sha256` in the C7a think-lines manifest. The build step prints both and stops if they differ.

## Steps (in order, with file paths)

Docker column: "yes" means Postgres must run (`docker compose up -d postgres`, 512 MB limit). Quit the Claude desktop app first. Image builds run in CI only, not on the laptop.

| # | Step | Docker |
|---|---|---|
| 1 | Branch | no |
| 2 | Pending skip, test first | yes (DB tests) |
| 3 | Engine hash file and copy script check | no |
| 4 | `premove-chess` dependency, Dockerfiles, CI path rule | no |
| 5 | Upload route: tests first, then code | yes (DB tests) |
| 6 | API client regeneration | no |
| 7 | Docs | no |
| 8 | Checks, push, PR, CI, /handoff | yes for pytest, then `docker compose stop` |

### Step 1. Branch
`git switch main`, `git pull --ff-only`, `git switch -c feat/move-facts-upload-post`.

### Step 2. Pending skip (own commit)
- Test first in `api/tests/test_games.py`: `test_pending_skips_game_without_export`. Insert one game with no `game_exports` row and one normal game. Expect 200 with only the normal game.
- `add_game` gets a keyword `with_export: bool = True`.
- Fix in `api/src/premove/games/router.py`, `list_pending`: build the list from games whose key is in `exports`. Log one `logger.warning` per missing key with our game uuid only, no username or Lichess id.
- Replace the comment "every key is found" with the reason for the skip.
- The list can come back shorter than `limit`. The browser asks again after uploads, so this is fine.

### Step 3. Engine hash file
- Run `npm ci --silent` if `node_modules/stockfish` is missing. Print the sha256 of `node_modules/stockfish/bin/stockfish-19-lite-single.js`. Compare with the C7a manifest value (`engine_sha256`, read with a one-line query, not the whole file). Stop on a mismatch.
- Create `web/lib/engine/engine.json`.
- `web/scripts/copy-engine.mjs`: read `../lib/engine/engine.json`, hash the npm file with `node:crypto`, exit 1 with "Engine file hash differs from lib/engine/engine.json. Update it and ENGINE_SHA256 together." About 10 lines.
- Run `npm run engine:copy -w @premove/web`: prints the copy line. Then `npm run format:check -w @premove/web` (Prettier checks JSON in web).

### Step 4. Dependency, Dockerfiles, CI rule (own commit)
- `api/pyproject.toml`: add `"premove-chess"` to `dependencies`. `uv lock`, then `uv sync --locked`. Only the `premove-api` entry in `uv.lock` changes. No new third-party package.
- `api/Dockerfile`: add `COPY packages/chess-core-py/src packages/chess-core-py/src` before the second `uv sync`. Update the line 13 comment: the image installs premove-chess, never ml.
- `workers/Dockerfile`: the same line and comment. The worker installs `premove-api`, which now pulls `premove-chess`.
- `.github/scripts/ci-changes.sh`: add `packages/chess-core-py/` to the `python` pattern. The API tests now run its code. Follow `docs/how-to/add-a-ci-path-rule.md`. Check with `printf 'packages/chess-core-py/src/premove_chess/parse.py\n' | bash .github/scripts/ci-changes.sh`: prints `python=true`.

### Step 5. Upload route
Tests first in `api/tests/test_games.py` (list under "Tests"). Then code in `api/src/premove/games/router.py`.

Route `POST /games/{game_id}/analysis`, on a separate `APIRouter(prefix="/games", tags=["games"], route_class=...)` or the same router with a route class.
- Body cap: generalize `LimitedBodyRoute` in `profile/router.py` with a class attribute `max_body_bytes = MAX_BODY_BYTES`. The games module subclasses it with `512 * 1024`. Guest upload keeps its 256 KB. About 5 changed lines.
- The `games` router switches to the limited route class. GET passes through unchanged.

Body models (pydantic, `extra="forbid"`, snake_case):
- `SearchSettings`: `nodes: Literal[10000]`, `multipv: Literal[2]`, `engine_sha256: Literal[ENGINE_SHA256]`. Any other value is 422 (ADR 0014).
- `CpEval {kind: "cp", cp: int}`, `MateEval {kind: "mate", mate: int}`, a discriminated union on `kind`, matching chess-core `Eval`.
- `EngineLine`: `eval`, `pv: list[UciMove]` of 1 to 20.
- `UploadFacts`: `drop` 0 to 100, `error_class`, `missed_mate`, `phase`, `center`, `motifs`, optional `clock_bucket`, `criticality`, `time_use`. Literal types reuse `premove_chess` `ErrorClass`, `Phase`, `Center`, `Motif`, `ClockBucket`, `Criticality`, `TimeUse`. No copied vocabularies.
- `UploadMove`: `ply` (0-based, `ge=0`), `eval_after`, `lines` of 1 to 2, `facts`.
- `AnalysisUpload`: `search`, `moves` of 1 to 300.
- `UploadResult`: `game_id`, `stored: bool`, `moves: int`.

Handler, in order:
1. Load the game with `SELECT ... FOR UPDATE` where `id = game_id` and the account belongs to the user. None gives 404 (hides other users' ids).
2. `analyzed_at` set gives 200 `{stored: false, moves: 0}`. Two concurrent uploads queue on the row lock, so the second sees `analyzed_at` and stores nothing.
3. Read the export with `PostgresGameStore(db).get_many([key])`. Missing export or `parse_game` returning `SkippedGame` gives 409 "Stored game cannot be replayed".
4. Ply checks: out of range (`ply >= len(moves)`), repeated, or not the user's color (`moves[ply].color != game.color`) give 422. Nothing is stored.
5. Build rows: `ply = ply + 1`, `epd` = first 4 fields of `fen_before`, `move_uci` = `uci`, `best_move_uci` = `lines[0].pv[0]`, `eval_cp` or `mate` from `eval_after`, `clock_ms` = `clock_after_cs * 10`, `think_ms` = `time_spent_cs(game, ply) * 10` (None stays None), `classification` = `error_class`, `tags` from facts, `lines` as sent (`model_dump`).
6. Tags, one string per fact: `phase:<v>`, `center:<v>`, `clock:<v>`, `criticality:<v>`, `time:<v>`, `motif:<v>`, `missed-mate`. `drop` is not stored.
7. One `insert(MoveAnalysis)` with all rows, then `UPDATE games SET analyzed_at = now(), engine_sha256 = ENGINE_SHA256`. Commit. Return 201 `{game_id, stored: true, moves: n}`.
- The 200 and 201 answers share `UploadResult`. The route sets `status_code=201` and returns a `JSONResponse` with 200 for the repeat. `responses={200: ...}` documents it.
- Helpers stay private in `router.py`: `_rows(game, color, upload)` and `_tags(facts)`. If `router.py` passes about 250 lines, move the body models to `games/schemas.py`.

### Step 6. API client
`uv run python -m premove.openapi_export packages/api-client/openapi.json`, then `npm run generate -w @premove/api-client`, then `npm run typecheck -w @premove/web`. No Docker.

### Step 7. Docs
See "Docs" below.

### Step 8. Finish
- Checks under "Done means". Then `docker compose stop`.
- Push `feat/move-facts-upload-post`, open the PR, confirm CI is green, including the `docker` job's image builds.
- Run /handoff before merge review.

## Files to create or change
- `api/src/premove/games/router.py` (pending skip, upload route, `ENGINE_SHA256`)
- `api/src/premove/profile/router.py` (`LimitedBodyRoute.max_body_bytes`)
- `api/pyproject.toml`, `uv.lock`
- `api/Dockerfile`, `workers/Dockerfile` (one COPY line and a comment each)
- `.github/scripts/ci-changes.sh` (one pattern)
- `web/lib/engine/engine.json` (new), `web/scripts/copy-engine.mjs`
- `api/tests/test_games.py`
- `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts` (generated)
- Docs listed below

## Tests (written first for chess logic)
`api/tests/test_games.py`, DB tests with `sign_in` and httpx `ASGITransport`. The fixture game is the existing 7-ply export line plus a `clock` and `clocks` field, so `clock_ms` and `think_ms` get checked.
- Pending: a game with no export row is left out. The other game returns. 200.
- Upload happy path (white user, plies 0, 2, 4, 6): rows match the server parse: EPD, UCI, `clock_ms`, `think_ms`, ply + 1. Tags and lines stored. `analyzed_at` and `engine_sha256` set. 201 `{stored: true, moves: 4}`. The game leaves the pending list.
- Mating move with `eval_after` mate 0 stores `mate = 0`, `eval_cp` NULL.
- Upload twice: second answer 200 `stored: false`. Row count unchanged.
- Another user's game: 404. Unknown uuid: 404. Unsigned: 401.
- Wrong `nodes`, `multipv` or `engine_sha256`: 422 (parametrized).
- Opponent's ply, out-of-range ply, repeated ply: 422, no rows, `analyzed_at` still NULL (parametrized).
- Export missing: 409, nothing stored.
- Body over 512 KB by header: 413. No `Content-Length`: 411.
- Guest upload keeps its 256 KB cap: existing `test_guest_upload.py` tests pass unchanged.
- `ENGINE_SHA256` equals `sha256` in `web/lib/engine/engine.json`.

## Done means (each check has a command and its expected result)
- `printf 'packages/chess-core-py/x\n' | bash .github/scripts/ci-changes.sh`: `python=true`.
- `npm run engine:copy -w @premove/web`: prints "Copied 2 engine files". With a wrong hash in `engine.json` it exits 1 (checked once by hand, then reverted).
- `uv run pytest -q --tb=short --basetemp <job tmp>/pt`: all pass, about 240 tests.
- `uv run mypy`, `uv run ruff check`, `uv run ruff format --check`: clean.
- `git diff --exit-code -- packages/api-client` after regeneration: exit 0.
- `npm run typecheck -w @premove/web` and `npm run format:check -w @premove/web`: pass.
- `pre-commit run --all-files` after staging new files: all pass.
- CI on the PR: all jobs green, including `docker` (api and worker images build with `premove-chess`).

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Docstrings on every new function, model and route. Route `summary` and `description` feed the API client.
- `docs/product/design-notes.md`, review change 3: "(Nov 23) D3 part 3b: the API now depends on `premove-chess`, reversing D3 part 2. The server replays the stored game, so it trusts the browser only for engine output."
- `docs/reference/schema-v1.md`: the tag strings, `clock_ms` and `think_ms` sources, and 0-based upload ply against 1-based stored ply. Check first what part 3a already wrote.
- `docs/explanation/decisions/0014-ml-models-run-on-the-server.md`: one line under "Data path" naming the route.
- `web/public/engine/README.md`: one line on `lib/engine/engine.json` and the hash check.
- `docs/product/phase-d-decisions.md`: "D3 part 3b done" line.
- `ARCHITECTURE.md`: the upload route in the `games` module entry.
- `docs/process/issues-log.md`: the session's issue lines.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Engine hash source (review change 2).
   - A: committed `web/lib/engine/engine.json`. The copy script checks npm against it. An API test checks the Python constant against it. Recommended. No ignored file, no skip, and no `npm ci` in the Python job. Part 4 imports the same file.
   - B: add `setup-node` and `npm ci` to the CI `python` job and hash `node_modules`. Adds a minute or two to every Python run and needs Node in the Python job.
2. Status for an upload to a game whose export is missing or does not parse.
   - A: 409 Conflict. Recommended. The game exists and is the user's, so 404 would mislead. The browser only gets ids from the pending list, so this should not happen in practice.
   - B: 404, the same as an unknown game. Fewer distinct answers, but hides a data fault.
3. Body cap per route. Generalize `LimitedBodyRoute` with a class attribute (recommended, about 5 lines), or copy the class into the games module (duplicate code).

## Risks and things out of scope
- A missing export keeps its game pending forever. The warning log shows it. A repair job is out of scope.
- The hash covers the engine `.js` file only, as `think_lines` does. A wasm-only change with the same `.js` would pass. An npm upgrade changes both files, so this is unlikely.
- The server trusts the browser's engine evals and facts. Abuse only harms the uploader's own training data.
- `parse_game` on each upload costs about 1 ms. Fine at this scale.
- Out of scope: the browser analysis and upload (part 4), the ML scoring job, the chess-core aborted-game fix, the TypeScript `Line` gaining a PV (part 4).
- Size estimate: about 170 lines of code, 15 config, 30 docs, 200 tests. About 415 without generated files. Step 2 and Step 4 are separate commits to keep the review readable.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `premove-chess` added to `api/pyproject.toml` (accepted in the parent plan, decision 1 A). Our workspace package. It brings python-chess (GPL-3.0), already in `uv.lock` through `ml`. Server use does not distribute the code. No new third-party package enters the lockfile.
- New file `web/lib/engine/engine.json`. Not a folder or dependency.
- No new service. No new top-level folder.

## Review (Cowork, 2026-11-24)

Verdict: approved with changes. Checklist items 1 to 11 pass. The engine hash chain settles review change 2 with no ignored file and no silent skip. The row lock makes repeat uploads safe. The CI path rule for `packages/chess-core-py/` is a good catch.

### Required changes
1. Check the engine lines against the replay. The server already has `fen_before` for each uploaded ply. Before storing, check that the first move of each line is legal in that position, using python-chess (already in through `premove-chess`). An illegal move gives 422 and stores nothing. Add one parametrized test case. This costs a few lines and keeps junk out of the ML training data, while the server still trusts the browser for evals.
2. Hash the wasm file too. Add `wasm` and `wasm_sha256` to `web/lib/engine/engine.json`, and have the copy script check both files. `engine_sha256` in uploads, `ENGINE_SHA256` and the C7a manifest stay the `.js` hash, so nothing else changes. This closes the "wasm-only change" risk at almost no cost.

### Decisions
1. Accepted A: the committed `web/lib/engine/engine.json`, checked by the copy script and an API test.
2. Accepted A: 409 for a game whose export is missing or does not replay.
3. Accepted: a `max_body_bytes` class attribute on `LimitedBodyRoute`. The guest upload keeps 256 KB.
