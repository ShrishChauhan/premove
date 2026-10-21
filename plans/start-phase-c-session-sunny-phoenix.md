# Plan: Session C4, engine pool

- Status: done (two-pass moved to C4b, which goes before C5)
- Session: C4
- Task: Engine worker pool, UCI wrapper, analysis queue with progress and cancel, Lichess eval reuse. Measure the two-pass speed idea.
- Branch: feat/engine-pool
- Date: 2026-10-21

## Context
- C2 (ADR 0011) chose the `stockfish` lite single-threaded build, 50,000 nodes, MultiPV 2, 4 workers. A full report takes 100 to 150 s on the phone. Partial results after 20 games are required.
- C3 merged `packages/chess-core` (`parseGames`, `userColor`, `Game`, `Move`, `Eval`). `web` does not depend on it yet.
- `web/app/lab/` is C2 spike code. ADR 0011 says C4 deletes or replaces it.
- Gap found while planning: an error size needs the eval before and after the user's move. C2 counted only the position before. When the user's move is not in the engine's top 2 lines, a second search on the position after is needed. This raises the position count above the ADR budget. Decision 1 covers it.

## Goal
- A reusable pool in `web/lib/engine/` that analyzes a user's moves from the middlegame and reports progress, partial results after 20 games, and cancel.
- `packages/chess-core` decides which moves need the engine and reuses Lichess evals.
- `/lab` runs the real pool on 50 games and shows the time to 20 games and to all games.
- `/lab` measures the two-pass idea: a shallow pass on every move, then 50,000 nodes only where the eval drops sharply. Numbers go into the docs. Adopting it is a later decision.

## Steps (in order, with file paths)
1. `git checkout main && git pull`, then `git checkout -b feat/engine-pool`. First commit: the Cowork doc edits on main (`docs/product/design-approach.md`, `phase-c-decisions.md`, `roadmap.md`, `design-notes.md`) plus this plan (Review change 5).
2. Rename commit (own commit, per lessons): `git mv web/app/lab/uci.ts web/lib/engine/uci.ts`, `git mv web/app/lab/uci.test.ts web/lib/engine/uci.test.ts`, `git mv web/app/lab/engine.ts web/lib/engine/worker-engine.ts`. Fix imports only.
3. Tests first, chess-core: `packages/chess-core/src/analysis-jobs.test.ts` (cases under Tests). Then `packages/chess-core/src/analysis-jobs.ts`:
   - `analysisJobs(game, color): AnalysisJob[]`. One job per user move from `division.middle` (default ply 20 when missing).
   - `AnalysisJob = { gameId, ply, uci, fenBefore, fenAfter, lichess?: { before: Eval; after: Eval } }`.
   - `fenAfter` is the next move's `fenBefore`. For the last move, chess.js plays the move.
   - `lichess` is set when Lichess has an eval after ply - 1 and after ply. The pool then skips the job.
   - Export from `packages/chess-core/src/index.ts`.
4. Tests first, UCI: add `toWhiteEval(score, fen)` to `web/lib/engine/uci.ts`. It turns a side-to-move score into the chess-core `Eval` (White's view). Tests in `uci.test.ts`.
5. `web/lib/engine/worker-engine.ts`: keep `startEngine`. It now implements an `Engine` interface from `pool.ts`: `analyze(fen, limit, multiPv)` and `quit()`. It sends `setoption name MultiPV` only when the value changes. Analyses return lines with `Eval` from White's view.
6. Tests first, pool: `web/lib/engine/pool.test.ts` with a fake engine (no Worker). Then `web/lib/engine/pool.ts`:
   - `poolSize(cores?: number): number`. Rule from Decision 2.
   - `analyzeGames(jobs, { createEngine, size, limit, signal, onProgress })`. Returns `MoveAnalysis[]` in job order.
   - One task per user move: search `fenBefore` (MultiPV 2). If the played move is not in the top 2 lines, also search `fenAfter` with MultiPV 1 on the same worker (Decision 1, Review change 1).
   - Each `MoveAnalysis` records `searches` (1 or 2) and `afterMs`, so the lab reports the share of moves that need the second search and the time it adds.
   - `MoveAnalysis = { gameId, ply, source: "engine" | "lichess", evalBefore, evalAfter, lines?: { uci, eval }[], ms, searches, afterMs }`.
   - Jobs run in game order (the export lists newest first), so games finish roughly in order.
   - `onProgress({ movesDone, movesTotal, gamesDone, gamesTotal, partialReady })`. `partialReady` turns true when the first `PARTIAL_REPORT_GAMES = 20` games are done (or all games, when there are fewer).
   - Cancel: `signal` aborts. The pool terminates all workers and rejects with an `AbortError`. A new run starts a new pool. Load time is under 1 s, so reuse is not worth the code.
   - Engine failure or timeout: start a new worker and retry the move once. A second failure records the move in `failed` and the run continues.
   - `web/package.json`: add `"@premove/chess-core": "^0.0.0"`. `web/next.config.ts`: add it to `transpilePackages`. `web/Dockerfile`: copy the `packages/chess-core` source into the build stage, next to `packages/api-client` (Review change 2). The CI docker job must stay green.
   - Size check (Review change 4): count hand-written lines before step 8. Above about 550, stop and move steps 8 to 10 (two-pass) to C4b, `feat/engine-two-pass`.
7. Replace the C2 lab. Delete `web/app/lab/bench.ts`, `bench.test.ts`, `positions.ts`, `positions.test.ts`. Change `web/app/lab/games.ts` to return the ndjson text, parsed with `parseGames`.
8. `web/app/lab/two-pass.ts` and `two-pass.test.ts` (tests first). Pure functions over two finished runs:
   - `winChance(eval)`: logistic curve on centipawns, the Lichess formula, written from the formula. Provisional: C5 owns the real classifier.
   - `simulateTwoPass(shallow, deep, threshold)`: flags moves whose shallow win-chance drop is at least `threshold`. Returns projected time, the share flagged, recall of deep-run errors (drop of 0.1 or more), and blunder recall (0.3 or more).
   - Projected time = shallow wall time + deep wall time x share flagged. Each move's time is measured, so this needs no third run.
9. `web/app/lab/lab-client.tsx` (rewrite), `web/app/lab/page.tsx` (comment only; production still returns 404):
   - "Fetch games", then "Analyze" (50,000 nodes, pool size from `poolSize`). Shows live progress, time to `partialReady`, total time, a "Cancel" button, and JSON.
   - "Run two-pass experiment" after an analysis: runs the shallow pass at 5,000 and at 10,000 nodes, then shows `simulateTwoPass` at thresholds 0.03, 0.05 and 0.08.
10. `git mv web/e2e/lab-bench.spec.ts web/e2e/lab-run.spec.ts` and rewrite it. Still gated by `LAB_BENCH=1`. It fetches a user, runs Analyze, then the experiment, and writes the JSON to `web/test-results/lab-run.json`.
11. Laptop run: `cd web && LAB_BENCH=1 LAB_USERS=<user> npx playwright test lab-run`. Phone run by Shrish: `npx next dev -H <laptop Wi-Fi IP>` (not 0.0.0.0, hot reload accepts only the bound host), open `http://<laptop Wi-Fi IP>:3000/lab`, copy the JSON. Exact steps go in the PR body and HANDOFF.md (Review change 3). Test user: Decision 3 B, named in the PR.
12. Docs (list below). Record the numbers.
13. Checks: the commands under "Done means".
14. Push `feat/engine-pool`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `packages/chess-core/src/analysis-jobs.ts`, `analysis-jobs.test.ts`
- Create: `web/lib/engine/pool.ts`, `pool.test.ts`, `web/app/lab/two-pass.ts`, `two-pass.test.ts`
- Move: `web/app/lab/{uci.ts,uci.test.ts,engine.ts}` to `web/lib/engine/{uci.ts,uci.test.ts,worker-engine.ts}`, `web/e2e/lab-bench.spec.ts` to `web/e2e/lab-run.spec.ts`
- Delete: `web/app/lab/{bench.ts,bench.test.ts,positions.ts,positions.test.ts}`
- Change: `packages/chess-core/src/index.ts`, `web/app/lab/{games.ts,lab-client.tsx,page.tsx}`, `web/package.json`, `package-lock.json`, `web/next.config.ts`, `web/Dockerfile`
- Docs: listed under Docs
- Size estimate: about 450 hand-written lines, tests included, plus about 300 deleted lab lines. See Decision 4.

## Tests (written first for chess logic)
- `analysis-jobs.test.ts` on `fixtures/lichess-50.ndjson` and `edge-cases.ndjson`:
  - Jobs start at `division.middle`. A game without division starts at ply 20.
  - Only the user's color. A game the user did not play gives no jobs.
  - `fenAfter` equals the next move's `fenBefore`. The last move's `fenAfter` comes from chess.js.
  - A game with Lichess evals gives jobs with `lichess` set. A game without gives none. Job counts match the fixture summary (games with `evals: 0`).
- `uci.test.ts`: `toWhiteEval` flips cp and mate for Black to move. Existing parse tests stay.
- `pool.test.ts` with a fake engine (scripted answers, controllable delay):
  - `poolSize`: undefined, 1, 2, 4, 8, 16 cores.
  - Results come back in job order with 1 and 4 workers.
  - A move in the top 2 lines needs one search. Another move needs two, the second with MultiPV 1. Evals before and after are correct.
  - Lichess jobs never reach the engine and keep `source: "lichess"`.
  - Progress counts rise to the totals. `partialReady` flips once, after game 20, and after the last game for fewer than 20 games.
  - Abort mid-run: every engine gets `quit()`, the promise rejects with `AbortError`, and no progress fires after that.
  - One failure retries on a new engine. Two failures land in `failed`. The run still finishes.
- `two-pass.test.ts`: `winChance` at 0 cp, plus and minus 300 cp, mate. `simulateTwoPass` on hand-made runs: flagged share, recall and projected time.

## Done means (each check has a command and its expected result)
- `npm test -w @premove/chess-core`: all pass, including the new job tests.
- `npm test -w @premove/web`: all pass. No test imports `Worker`.
- `npm run lint -w @premove/web`, `npm run typecheck -w @premove/web`, `npm run format:check -w @premove/web`, and the chess-core equivalents: clean.
- `uvx pre-commit run --all-files`: passes, gitleaks included.
- Laptop: `LAB_BENCH=1 npx playwright test lab-run` passes. The JSON shows 50 games analyzed with no `failed` moves.
- Phone (Shrish): 4 workers, a user with few Lichess-analyzed games. `partialReady` at 60 s or less. All 50 games at 150 s or less (ADR 0011 budget). If the second search makes it slower, the PR says so with the numbers.
- Two-pass table recorded in the docs: time, share flagged and error recall per shallow limit and threshold.
- CI green on the PR.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- TSDoc on every export (lint enforces it).
- `ARCHITECTURE.md`: add `web/lib/engine/` to the code map. Update step 3 of the instant report flow.
- ADR 0011: add a short "Follow-up (C4)" note. The bench moved to `lab-run.spec.ts`. The old grid lives in commit eb4c434. Real position counts include the second search.
- `docs/product/phase-c-decisions.md`, Engine section: real speed numbers and the two-pass table.
- `docs/product/design-notes.md`: one dated line with the C4 result.
- `docs/reference/glossary.md`: "analysis job", "partial report", "two-pass analysis".
- `packages/chess-core/README.md`: the `analysisJobs` export.
- A new ADR only if Shrish adopts the two-pass idea. That waits for a later session.

## Decisions for Shrish (plain language: options, recommendation, why)
1. How to get the eval after the user's move.
   - A: search the position before (MultiPV 2). When the user's move is one of the 2 lines, reuse its eval. Otherwise search the position after too. (Recommended: correct error sizes at the lowest cost. It adds roughly 30 to 60 % more searches. The lab measures the real share.)
   - B: search every ply from the middlegame, both sides, like Lichess. About 2x the searches.
   - C: search only the position before. Errors outside the top 2 have no size. C5 could not grade them.
2. Pool size rule.
   - A: `min(4, hardwareConcurrency)`, 2 when the browser does not say. (Recommended: matches the C2 measurements. The page thread does little work while the engines run.)
   - B: `min(4, hardwareConcurrency - 1)`, at least 1. Keeps one core free for the page. Costs about a quarter of the speed on a 4-core laptop.
3. Test user for the phone run.
   - A: your own Lichess account, if most of your games have no Lichess analysis. (Recommended: the worst case for analysis time is a user with no analyzed games.)
   - B: name another active blitz player with few analyzed games.
4. Size.
   - A: keep the pool and the experiment in one PR, about 450 lines. (Recommended: the experiment reuses the pool and the lab page. Splitting adds a session for little gain.)
   - B: split. The experiment moves to `feat/engine-two-pass` (C4b).

## Risks and things out of scope
- Out of scope: move classification and tags (C5), report math (C6), the analyzing screen (C7). `winChance` in `two-pass.ts` is provisional lab code. C5 writes the real one in chess-core.
- Out of scope: adopting the two-pass idea in the pool. This session only measures it.
- Lichess evals have no second line, so reused moves have no `lines`. C5 decides whether to re-analyze them (ADR 0011).
- The two-pass time is projected from measured times per move, not run end to end. Parallel workers make the projection slightly optimistic. The PR states this.
- Shallow evals can miss tactics. The recall columns show how many real errors it would miss.
- Decision 1A may push the phone time past 150 s. Then the PR reports the numbers and the next step goes to Shrish. No limit change without a decision.
- A worker that crashes sends no error event. The 120 s timeout from C2 stays. A lower timeout is out of scope.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `@premove/chess-core` in `web/package.json`: internal workspace package (C3). The pool needs its `Game` and `Eval` types and the job builder. No third-party dependency.
- `web/lib/engine/` is a new folder inside `web/`, not top-level.
- Otherwise none.

## Build notes
- Size rule (Review change 4) triggered: about 720 added lines before step 8. Step 8 and the two-pass parts of steps 9 and 10 move to C4b, `feat/engine-two-pass`. `/lab` keeps Analyze and Cancel.
- Decision 3 B: test user `german11` (blitz, 4 of 48 standard games analyzed by Lichess).
- Lichess returns 404 to the HeadlessChrome user agent. `lab-run.spec.ts` sends a Chrome user agent.
- The e2e spec takes `LAB_USER` (one user), not `LAB_USERS`.
- Laptop run: 730 engine moves, 51 % needed a second search, 325 s. Another process kept 2 of 4 cores busy, so the time is not a speed result. The phone run decides the budget.

## Accepted decisions
- 1 A, 2 A, 4 A. Decision 3: B (no username given). The PR names the user.

## Review (Cowork, 2026-10-21)
Verdict: approve with changes.

Checked: the plan found a real gap in ADR 0011. An error size needs the eval after the user's move, and C2 only counted the position before. Decision 1A fixes it at the lowest cost. The pool is tested with a fake engine, so unit tests need no Worker. Cancel, retry once, and `partialReady` after 20 games match ADR 0011. The two-pass idea is measured from per-move times without a third run, and the plan states that the projection is slightly optimistic.

Required changes:
1. The second search (position after the user's move) needs only the eval, not two lines. Run it with MultiPV 1. Record the share of moves that need it and the time it adds.
2. `web/Dockerfile`: web now imports `@premove/chess-core` source through `transpilePackages`. Copy `packages/chess-core` (source, not only `package.json`) into the build stage, next to `packages/api-client`. The CI docker job must stay green.
3. Phone run: use `npx next dev -H <laptop Wi-Fi IP>`, not `-H 0.0.0.0` (the C2 lesson: hot reload accepts only the bound host). Put the exact steps in HANDOFF.md or the PR body, as in C2. If Shrish has no suitable account (Decision 3), use B and name the user in the PR.
4. Size: Decision 4 A, with a split rule. If hand-written lines pass about 550 before step 8, stop and move the two-pass experiment to C4b.
5. Commit the uncommitted Cowork doc edits on main in the first commit: `docs/product/design-approach.md` (new), `docs/product/phase-c-decisions.md` (C6b row, C7 and C8 wording, Phase D and E planning note), `docs/product/roadmap.md`, `docs/product/design-notes.md`. Vale warnings on them are fine.

Decisions: accept 1 A, 2 A, 4 A. Decision 3: Shrish answers in the build prompt.

Notes:
- The win-chance thresholds 0.1 and 0.3 are close to the Lichess inaccuracy and blunder levels. Fine for the experiment. C5 sets the real ones with hand-checked fixtures.
- Keep `/lab` returning 404 in production.
