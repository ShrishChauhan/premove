# Plan: Session C2, engine spike

- Status: in progress
- Session: C2
- Task: Lab page that fetches one user's games in the browser and benchmarks engine builds in workers. Write the engine ADR.
- Branch: feat/engine-spike
- Date: 2026-10-21

## Context
- C1 (docs lint) is done. PR #17 waits for Cowork merge review. Start C2 from main after #17 merges.
- `docs/product/phase-c-decisions.md` makes two choices that C2 must confirm with facts:
  - Import: the browser calls the Lichess games export directly. This needs CORS.
  - Engine: switch from `@lichess-org/stockfish-web` to the `stockfish` npm package if it fits. Pick a search limit.
- ADR 0004 says the C2 result becomes a new decision record.
- Facts gathered during planning (to verify in the browser during the build):
  - The Lichess API answers with `access-control-allow-origin: *`. A curl test from this machine got a 404 for two users, so the browser test still decides.
  - `stockfish` 19.0.1 (GPL-3.0) ships `stockfish-19-lite-single.{js,wasm}` (about 1.9 MB) and `stockfish-19-single.{js,wasm}` (about 99 MB). Single builds need no SharedArrayBuffer.
  - `@lichess-org/stockfish-web` 0.5.0 is AGPL-3.0-or-later. Its threaded builds need cross-origin isolation (COOP and COEP headers).
- The web app has no lab page or engine code yet. `web/public/` holds only `.gitkeep`.

## Goal
- Confirm or reject browser CORS for `GET https://lichess.org/api/games/user/{username}` with ndjson.
- Measure load time, positions per second and memory for each candidate build at 1, 2 and 4 workers.
- Choose the engine package, the build and the search limit. Record them in ADR 0011 with the numbers.

## Steps (in order, with file paths)
1. Check out main after PR #17 merges. Create `feat/engine-spike`. Update the C1 rows in `docs/process/issues-log.md` with the Cowork answers (review change 6).
2. Install dependencies in the web workspace:
   - `npm install --save-exact -w @premove/web chess.js@1.4.0`
   - `npm install --save-dev --save-exact -w @premove/web stockfish@19.0.1`
   - Check `web/package.json` afterward. Only these two lines change.
3. Add `web/scripts/copy-engine.mjs`. It copies the lite-single build and `Copying.txt` from `node_modules/stockfish/bin` into `web/public/engine/`. The flag `--full` also copies the 99 MB single build for the lab run only.
4. Add `"engine:copy": "node scripts/copy-engine.mjs"` plus `predev` and `prebuild` scripts that call it in `web/package.json`. Add `web/public/engine/*` to `.gitignore`, except `web/public/engine/README.md`.
5. Add `web/public/engine/README.md`: the GPL-3.0 notice, the package version, the source link and the copy command.
6. Tests first: write `web/app/lab/uci.test.ts` and `web/app/lab/positions.test.ts`. Run them. They fail.
7. Add `web/app/lab/uci.ts`: `parseInfo(line)` returns depth, multipv, score (cp or mate), nodes and the first PV move. `parseBestMove(line)` returns the move.
8. Add `web/app/lab/positions.ts`: `userPositions(game, username)` replays the SAN moves with chess.js. It returns the FEN before each user move from the middlegame ply (Lichess `division.middle`, else ply 20). It skips plies that have a Lichess eval in `analysis`.
9. Add `web/app/lab/games.ts`: `fetchGames(username, max)` calls the export with the Phase C parameters and `Accept: application/x-ndjson`. It returns parsed games, the HTTP status and the time taken. It reports a CORS failure, a 404 and a 429 as distinct errors.
10. Add `web/app/lab/engine.ts`: `startEngine(url)` creates `new Worker(url)`, sends `uci`, `setoption name Hash value 16`, `setoption name MultiPV value 2`, `isready`. It resolves with the load time at `readyok`. `analyze(fen, limit)` sends `position fen` and `go nodes N` or `go depth D`. It resolves with the parsed lines and the elapsed time.
11. Add `web/app/lab/bench.ts`: `runBench(positions, build, workers, limit)` shares the positions over N engines. It returns positions per second, median and p95 ms, load time and `performance.memory` where the browser has it. `summarize(times)` is a pure function with a test.
12. Add `web/app/lab/page.tsx` (server shell, calls `notFound()` when `NODE_ENV` is `production`, so `/lab` never ships) and `web/app/lab/lab-client.tsx` ("use client"). Controls: username, build, workers (1, 2, 4), limit. A results table and a "copy JSON" button. A "run grid" button runs every build, worker count and limit in turn.
13. Add `web/e2e/lab-bench.spec.ts`. It skips unless `LAB_BENCH=1`, so `npm run e2e` and CI skip it. It opens `/lab` in headless Chromium, fetches 50 games, runs the grid and writes the JSON to `web/test-results/` (gitignored). With `LAB_BENCH=1`, `web/playwright.config.ts` starts only `npm run dev`, because `/lab` returns 404 in a production build. Claude Code runs it. The Lichess CORS check runs in the same real browser.
14. Grid: builds lite-single and single (`--full` copied), workers 1, 2, 4, limits `nodes 50k, 100k, 200k` and `depth 10, 12`. Record the real position count for 50 games after the middlegame and Lichess-eval skips.
15. Quality check: for 50 positions, compare each limit with `depth 18` lite-single. Record the best-move match percent and the share of positions where the eval differs by more than 50 cp. The chosen limit is the cheapest one with good agreement inside the 30 to 50 second budget.
16. Repeat the lite-single grid with 4x CPU throttling (CDP `Emulation.setCPUThrottlingRate`) as the slow-phone estimate. Shrish runs the phone test (Decision 3) from the exact steps in the PR body. Wait for his numbers. If he cannot run it this session, mark the phone row "pending" in the ADR.
17. Write ADR 0011 with the numbers. Update the docs listed under "Docs".
18. Run every check under "Done means". Commit in small steps.
19. Push `feat/engine-spike`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- Create: `web/scripts/copy-engine.mjs`, `web/public/engine/README.md`
- Create: `web/e2e/lab-bench.spec.ts`
- Change: `web/playwright.config.ts`, `docs/process/issues-log.md`
- Create: `web/app/lab/{page.tsx,lab-client.tsx,uci.ts,uci.test.ts,positions.ts,positions.test.ts,games.ts,engine.ts,bench.ts,bench.test.ts}`
- Create: `docs/explanation/decisions/0011-stockfish-lite-single-engine.md` (title follows the result)
- Change: `web/package.json`, `package-lock.json`, `.gitignore`, `web/README.md`
- Change docs: listed under "Docs"
- Estimate: about 350 hand-written lines, plus the lockfile.

## Tests (written first for chess logic)
- `uci.test.ts`: parses an `info` line with `score cp`, one with `score mate -3`, one with `multipv 2`. Ignores `info string` lines. Parses `bestmove e2e4 ponder e7e5` and `bestmove (none)`.
- `positions.test.ts`: a short inline game. Returns only the user's positions as White and as Black. Starts at `division.middle`. Falls back to ply 20 without `division`. Skips plies with a Lichess eval.
- `bench.test.ts`: `summarize` returns count, positions per second, median and p95 for a known list.
- No unit test for the worker and fetch code. The `LAB_BENCH=1` Playwright run in steps 13 to 16 covers it. C4 adds a fake-engine test for the real pool.

## Done means (each check has a command and its expected result)
- `npm test -w @premove/web`: all tests pass, including the 3 new files.
- `npm run lint -w @premove/web`, `npm run typecheck -w @premove/web`, `npm run format:check -w @premove/web`: no errors.
- `npm run build -w @premove/web`: build passes. `prebuild` copies the engine files.
- `git ls-files web/public/engine`: lists only `README.md`.
- `uvx pre-commit run --all-files`: passes (Vale warnings allowed).
- `LAB_BENCH=1 npx playwright test lab-bench` (in `web/`): passes and writes the JSON. `npm run e2e` without it skips the spec.
- ADR 0011 states: CORS result, position count for 50 games, best-move match and eval-gap share, the C4 removal of `/lab`, load time, positions per second per build and worker count, memory, the agreement table, the chosen package, build and limit.
- CI on the PR: all jobs green.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on every export in `web/app/lab/`.
- New ADR `docs/explanation/decisions/0011-*.md`. Add it to the index in `docs/explanation/decisions/README.md`.
- ADR 0004: add a "More information" link to ADR 0011. Status stays accepted.
- `docs/product/architecture-stack-and-costs.md`: the engine row and the GPL line name the chosen package.
- `docs/product/phase-c-decisions.md`: mark Import and Engine as confirmed (or rejected) by C2, with a link to ADR 0011.
- `docs/reference/versions.md`: add `stockfish` 19.0.1 and `chess.js` 1.4.0 with the reason.
- `web/README.md`: the lab page entry point and `npm run engine:copy`.
- `docs/reference/glossary.md`: add "search limit" if the term is new there.
- `docs/product/design-notes.md`: one line if the result changes a Phase C plan.

## Decisions for Shrish (plain language: options, recommendation, why)
1. How do engine files reach `web/public/engine/`?
   - A: a copy script from the pinned npm package. The files stay out of git. (Recommended: no binaries in git, and the version lives in one place.)
   - B: commit the 1.9 MB files. Simpler deploys, but binaries in history and a second place for the version.
2. Test `@lichess-org/stockfish-web` too?
   - A: no. Record the facts against it (AGPL, needs COOP and COEP, hard to load). Test it only if lite-single misses the budget. (Recommended: your Oct 21 decision makes it the fallback, not a rival.)
   - B: yes. It adds an AGPL package and cross-origin isolation headers on `/lab`. About 100 more lines.
3. Measure on a real phone?
   - A: yes, once. Run `npx next dev -H 0.0.0.0` and open the lab on your phone over Wi-Fi. (Recommended: the slow-phone number decides partial results in C4.)
   - B: no. Use only the 4x CPU throttle estimate.
4. Add chess.js now, in `web`, instead of in C3? Recommended yes: the lab needs it to turn SAN into FENs. C3 moves the dependency to `packages/chess-core`.

## Risks and things out of scope
- Out of scope: the real engine pool, queue, cancel and progress (C4). ndjson parsing into typed games (C3). Tags (C5). The lab code is a spike. C3 and C4 replace its parts.
- Memory: `performance.memory` exists only in Chrome and counts only the JS heap. The ADR also records the Chrome Task Manager reading by hand and states the limit.
- The full single build is 99 MB. It is copied only with `--full` for the local run. It never ships.
- Lichess could rate-limit the test. The lab fetches at most 50 games per click and shows a 429 clearly.
- If CORS fails, the ADR records it and the import falls back to our API with the shared rate limiter. That change waits for its own session.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `chess.js` 1.4.0 (BSD-2-Clause), web dependency. Reason: turn Lichess SAN moves into FENs for the engine. Already chosen in `phase-c-decisions.md`, "Chess libraries".
- `stockfish` 19.0.1 (GPL-3.0), web devDependency. Reason: the source of the engine files the copy script serves. It runs only as a separate worker file, through UCI messages.
- New folders inside `web/`: `web/scripts/`, `web/app/lab/`, `web/public/engine/`. No new top-level folder. No new service.

## Review changes applied
- 1: Playwright bench spec (steps 13, 14). 2: phone steps in the PR body (step 16). 3: `notFound()` in production (step 12). 4: best-move match and 50 cp gap (step 15). 5: position count (step 14). 6: issues-log answers (step 1).
- Decisions accepted: 1 A, 2 A, 3 A, 4 yes.

## Review (Cowork, 2026-10-21)
Verdict: approve with changes.

Checked: the plan tests both open bets (CORS and engine speed) before any feature work. Tests come first for the pure parts (UCI parsing, positions, summary). `chess.js` 1.4.0 and `stockfish` 19.0.1 match phase-c-decisions. The copy script keeps GPL binaries out of git and serves the engine as separate files, as ADR 0004 requires. Benchmarking with MultiPV 2 matches the real report workload.

Required changes:
1. Say who runs steps 13 to 16. Recommended: a Playwright script, not hand clicks. Add `web/e2e/lab-bench.spec.ts` that opens `/lab`, runs the grid in headless Chromium and writes the JSON to `web/test-results/` (gitignored). Tag it so `npm run e2e` and CI skip it (for example `test.skip(!process.env.LAB_BENCH)`). Run it with `LAB_BENCH=1`. This makes the numbers repeatable and needs no clicks from Shrish. The Lichess CORS check runs in the same real browser, so it counts.
2. Shrish's part is only the phone run (Decision 3). Write the exact steps for him in HANDOFF.md or the PR body: the command, the URL with the laptop's LAN address, which button to press, and what to paste back. Stop and wait for his numbers before writing the ADR. If he cannot run it this session, write the ADR with the 4x throttle number and mark the phone row "pending".
3. `/lab` must not ship. In `web/app/lab/page.tsx`, call `notFound()` when `process.env.NODE_ENV === "production"`, and say why in TSDoc. Note in the ADR that C4 deletes or replaces `/lab`.
4. Step 15: "win-chance grade" needs C5 code. For the spike, measure two simpler things against depth 18: best-move match percent, and the share of positions where the eval differs by more than 50 cp. Record both.
5. The ADR records the real position count for 50 games after the middlegame and Lichess-eval skips. The time budget depends on it.
6. Commit the uncommitted lines in `docs/process/issues-log.md` if any exist on main at branch time. Add my answers to the C1 items: Vale list confirmed ("set up" stays flagged, use "install" or "configure"), the `npm ci` note is enough (closed), api-client lint in C3 (keep open).

Decisions: accept all 4 as recommended (1 A, 2 A, 3 A, 4 yes).

Notes:
- The GPL notice in `web/public/engine/README.md` is right for now. A visible "engine: Stockfish, GPL-3.0, source link" line in the app footer comes with the report UI (C8).
- The curl 404 for two users is odd. If the browser also gets 404, check the username spelling before you call it a CORS failure.
