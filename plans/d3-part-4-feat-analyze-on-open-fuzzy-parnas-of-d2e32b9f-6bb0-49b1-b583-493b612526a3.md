# D3 part 4: analyze pending games on open

- Status: done (step 12 live check open, see HANDOFF.md)
- Session: D3 part 4
- Task: The browser analyzes pending games on open and uploads the results.
- Branch: feat/analyze-on-open (new, from main at 1dcf0a1, which holds #72)
- Date: 2026-11-23

## Context
- Part 3a added `GET /games/pending`. Part 3b added `POST /games/{game_id}/analysis` (`api/src/premove/games/schemas.py`).
- Nothing in the web app calls either route yet. Synced games stay pending forever.
- This part closes the D3 data path of ADR 0014, step 1 and 2: browser engine, then upload.

## Goal
- A signed-in user opens the home page. The browser fetches pending games, analyzes each with the report pipeline, and uploads one game per request.
- Each uploaded line comes from the 10,000-node MultiPV 2 search, with its PV, as `SearchSettings` demands.
- `engine_sha256` comes from `web/lib/engine/engine.json`, not a copied string.

## Findings that shape the plan
1. **Two-pass lines.** `analyzeTwoPass` in `web/lib/engine/pool.ts` keeps the 50,000-node lines when a move is flagged. The API accepts only 10,000-node lines. So the pool must also keep the shallow lines.
2. **No PV today.** `parseInfo` in `web/lib/engine/uci.ts` stops at the first PV move. The chess-core `Line` is `{ uci, eval }`.
3. **Games with no jobs.** `analysisJobs` starts at the middlegame (ply 20 by default). A short game has no user jobs. The API requires at least one move. Such a game would stay pending and block the list. See Decision 1.
4. **Failed moves.** The pool leaves failed engine moves out and Lichess moves without lines. The upload needs every move with at least one line. A game with any gap is skipped this open and retried next open.

## Steps (in order, with file paths)
1. Branch `feat/analyze-on-open` from main.
2. **PV in UCI parsing (tests first).** `web/lib/engine/uci.test.ts`: `parseInfo` returns `pv` with every PV move. `web/lib/engine/uci.ts`: `InfoLine` gains `pv: string[]`. `move` stays as `pv[0]`.
3. **PV on Line.** `packages/chess-core/src/types.ts`: `Line` gains optional `pv?: string[]` ("principal variation in UCI, first move equals `uci`"). Optional, so fixtures and golden tests stay unchanged.
4. `web/lib/engine/worker-engine.ts`: map `pv: info.pv` into each `Line`.
5. **Shallow lines kept (tests first).** `web/lib/engine/pool.test.ts`: a flagged move keeps the shallow lines in `shallowLines`. A shallow-kept move has none. `web/lib/engine/pool.ts`: `MoveAnalysis` gains `shallowLines?: Line[]`, set in `analyzeTwoPass` when the full pass wins.
6. **Empty upload (Decision 1, option A).** `api/src/premove/games/schemas.py`: `AnalysisUpload.moves` gets `min_length=0`. Tests: `api/tests/test_schema_games.py` accepts an empty list. `api/tests/test_games.py` gets `test_upload_without_moves_marks_game_analyzed` (201, 0 rows, game leaves the pending list). Regenerate the client per `docs/how-to/regenerate-the-api-client.md`.
7. **Upload body builder (tests first).** New `web/lib/analysis/upload-body.ts` and `upload-body.test.ts`:
   - `UPLOAD_SEARCH = { nodes: TWO_PASS.shallow.nodes, multipv: 2, engine_sha256: engine.sha256 }`, with `import engine from "@/lib/engine/engine.json"`.
   - `uploadBody(game, jobs, analyses)` returns the body, or `null` when a job has no analysis or no lines.
   - Per move: `ply`, `eval_after`, `lines` from `shallowLines ?? lines`, each `{ eval, pv }`. PV is cut to 20 moves. A line without `pv` sends `[uci]`.
   - `facts` from chess-core `moveFacts`, renamed to snake case. `clockBucket`, `criticality` and `timeUse` are left out when undefined.
   - Tests: a test asserting `TWO_PASS.shallow` is `{ nodes: 10000 }` and the hash matches `engine.json`. Flagged move sends shallow lines. Lichess move sends its line-search lines. Missing lines give `null`. No jobs give an empty `moves` list. Snake-case facts match the generated `components["schemas"]["UploadFacts"]` type (compile check).
8. **Pending flow (tests first).** New `web/lib/analysis/run-pending.ts` and `run-pending.test.ts`, shaped like `web/lib/report/run-report.ts`, with injected deps (`fetchPending`, `upload`, `createEngine`, `size`, `signal`, `onUpdate`).
   - Loop: fetch pending (limit 10). Drop ids already tried this run. Stop when none are left, or after `MAX_GAMES_PER_OPEN = 20` games done or skipped. Both end `done`. (Review change 1)
   - Per game: `parseGame(JSON.parse(export))`, `analysisJobs(game, color)`, then `analyzeGames` with `FULL_LIMIT`, `TWO_PASS` and `lichessLines: TWO_PASS.shallow`, as the report does. One pool run per game, so a closed tab loses at most one game.
   - Upload with `POST /games/{id}/analysis`. 201 and 200 count as done. 404, 409, 422, a parse skip or a `null` body count as skipped. 401 ends with `signed-out`. A network error ends with `error`. Abort ends with `cancelled`.
   - State: `{ kind: "running", done, skipped }`, then `done`, `signed-out`, `error` or `cancelled`.
   - Tests use a fake engine and fake fetches: uploads every game, skips a failed game and does not retry it in the same run, stops on 401, stops on abort, ends when the second fetch returns only tried ids, 25 pending games process 20 and end `done` (Review change 1).
   - API calls go in `web/lib/analysis/api.ts` via `createApiClient("/api")`, like `saveTrainingSettings`. Covered by two small tests with a fake fetch.
9. **Home page hook.** New client component `web/app/analyze-on-open.tsx`. It starts `runPending` in `useEffect`, aborts on unmount, and shows one unstyled line with `data-testid="analysis-status"` ("Analyzing new games: 3 done"). `web/app/page.tsx` renders it in the signed-in branch only.
10. Docs (see Docs).
11. Checks: `npm run test -w @premove/web`, `npm run test -w @premove/chess-core`, `npm run typecheck -w @premove/web`, `npm run format:check -w @premove/web`, `npm run lint -w @premove/web`. API: `uv run pytest -q --tb=short tests/test_games.py tests/test_schema_games.py`, mypy, ruff.
12. Live check (needs Docker, see Done means). First quit the Claude desktop app and other heavy apps. Stop if the laptop stops responding, record it in HANDOFF, no retry loop. (Review change 3)
13. Push `feat/analyze-on-open`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- Change: `web/lib/engine/uci.ts`, `uci.test.ts`, `worker-engine.ts`, `pool.ts`, `pool.test.ts`
- Change: `packages/chess-core/src/types.ts`
- Change: `api/src/premove/games/schemas.py`, `api/tests/test_games.py`, `api/tests/test_schema_games.py`
- Regenerated: `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts`
- New: `web/lib/analysis/upload-body.ts`, `upload-body.test.ts`, `run-pending.ts`, `run-pending.test.ts`, `api.ts`, `api.test.ts`
- New: `web/app/analyze-on-open.tsx`. Change: `web/app/page.tsx`
- Docs listed below.

## Tests (written first for chess logic)
- vitest: `uci.test.ts` (PV parse), `pool.test.ts` (shallow lines), `upload-body.test.ts` (body mapping), `run-pending.test.ts` (flow), `api.test.ts` (status mapping).
- pytest: empty upload, schema and route.
- No new Playwright spec. The home page reads `/me` on the Next server, so a mocked browser route cannot sign a user in. A real signed-in spec needs a seeded database in CI. See Decision 2.

## Done means (each check has a command and its expected result)
- `npm run test -w @premove/web`: all pass, new tests included.
- `npm run test -w @premove/chess-core`: all pass, golden tests unchanged.
- `npm run typecheck -w @premove/web`: exit 0. This also proves the body matches the generated `AnalysisUpload` type.
- `uv run pytest -q --tb=short` in `api/`: all pass (needs Postgres in Docker).
- `git diff --exit-code -- packages/api-client` after regeneration: exit 0.
- Live check (Docker for Postgres, Shrish quits the desktop app): sign in locally, run one sync, open home. `analysis-status` counts up. Then `SELECT count(*) FROM games WHERE analyzed_at IS NULL` drops to 0 or to the skipped count. Stop the containers after.
- CI on the PR: all jobs green.

## Docker
- Steps 2 to 5 and 7 to 9: no Docker. Vitest runs in Node with fake engines.
- Step 6 API DB test: Docker (Postgres only).
- Step 12 live check: Docker (Postgres only, Valkey not needed). API, web and a one-off sync run natively.
- Client regeneration: no Docker. It exports the schema from code.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on every new export, like `run-report.ts`.
- `docs/process/issues-log.md`: "D3 part 4 re-analyzes games the report already analyzed. Reuse the IndexedDB results later." (Review change 2)
- `docs/product/phase-d-decisions.md`: "D3 part 4 done" line. D3 is then done.
- ADR 0014: one line in "Data path": lines come from the shallow pass, also when the full pass sets the evals.
- `ARCHITECTURE.md`: add `web/lib/analysis/`.
- `web/lib/engine/README` (if it lists `Line` fields): note `pv` and `shallowLines`.
- `docs/reference/schema-v1.md` or design notes: empty upload marks a game analyzed with no rows.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Short games with no analyzed moves.** A game that ends before the middlegame has nothing to upload. The API now rejects an empty upload, so such a game stays pending forever and fills the list.
   - A (recommended): the API accepts `moves: []` and marks the game analyzed with no rows. One-line schema change, two tests, client regenerated.
   - B: the browser skips such games. They then stay in the pending list and push real games out after enough short games.
   - Why A: it ends the loop at the source and needs no new state.
2. **Playwright.** A signed-in spec needs the API and a seeded database in CI.
   - A (recommended): unit tests plus the manual live check this session. Add the signed-in spec when D5 builds a player page with mocked API, as its row plans.
   - B: add a spec now, with a seed script and the API in the e2e job. Adds well over 100 lines and CI time.
3. **Pool run per game vs one run for all.** Per game restarts the engine workers for each game. It costs one engine load (ADR 0011 measured well under a second) per game. A closed tab then loses at most one game. Recommended: per game.

## Risks and things out of scope
- Size: about 450 to 500 changed lines with tests, without the generated client. Close to the 400 guide. If it passes 550, split step 9 into its own PR.
- A game that fails every time is retried on every open. Rare, since a move gets a second engine try. Logged in the issues log if seen.
- Battery and data on phones: runs only while the home page is open. No background run. A per-open cap is out of scope until real use shows a need.
- Out of scope: showing results, the session generator (D4), the worker ML scoring of ADR 0014 steps 3 and 4, styling.
- The engine hash is a constant from `engine.json`. The browser cannot prove which file ran. Same trust as the report.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. `web/lib/analysis/` is a new folder inside `web/lib`, not top level.

## Review (Cowork, 2026-11-24)

Verdict: approved with changes. Checklist items 1 to 11 pass. The four findings are real and each has a fix in the steps. Taking the PV from the 10,000-node pass keeps the upload honest to `SearchSettings`. The compile check against the generated `UploadFacts` type is a good guard.

### Required changes
1. Cap the work per open. The first sync stores 100 games, and every one is pending. Uncapped, the first open of the home page on a phone would run the engine for many minutes. Add `MAX_GAMES_PER_OPEN = 20` in `run-pending.ts`. The loop stops after 20 games are done or skipped, and the state ends `done`. The newest games go first, so later opens work through the rest. Add one test: 25 pending games, so 20 get processed and the run ends `done`.
2. Overlap with the report. The guest report already analyzes the last 50 games in the browser, so some games get analyzed twice. Do not fix it here. Add one issues log line: "D3 part 4 re-analyzes games the report already analyzed. Reuse the IndexedDB results later."
3. The live check needs real Lichess sign-in, the API, the web dev server and Postgres at once. Before step 12, quit the Claude desktop app and every other heavy app. Stop if the laptop becomes unresponsive, and record it in HANDOFF. Do not retry in a loop.

### Decisions
1. Accepted A: the API accepts `moves: []` and marks the game analyzed with no rows.
2. Accepted A: unit tests plus the manual live check. The signed-in Playwright spec waits for D5.
3. Accepted: one pool run per game.
