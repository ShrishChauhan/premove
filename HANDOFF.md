# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-21
- Task: Session C4 (engine pool), plan plans/start-phase-c-session-sunny-phoenix.md
- Branch: feat/engine-pool
- Status: done. PR #21 open (https://github.com/ShrishChauhan/premove/pull/21), CI run 39646509163 green.

## Done
- `packages/chess-core/src/analysis-jobs.ts`: `analysisJobs(game, color)`, `AnalysisJob`, `DEFAULT_MIDDLEGAME_PLY = 20`. Reuses Lichess evals before and after the move.
- `web/lib/engine/pool.ts`: `analyzeGames`, `poolSize` (min(4, cores), 2 when unknown), `PARTIAL_REPORT_GAMES = 20`, `Engine`, `MoveAnalysis`, `Progress`. Cancel by `AbortSignal`, one retry on a new worker.
- A second search with MultiPV 1 runs after the move when the played move is not in the top 2 lines (Review change 1).
- `web/lib/engine/uci.ts` `toWhiteEval`. `worker-engine.ts` `startEngine` implements `Engine` and switches MultiPV per search.
- `/lab`: Fetch games, Analyze, Cancel, JSON. C2 grid deleted. `web/e2e/lab-run.spec.ts` (LAB_BENCH=1, LAB_USER, default `german11`).
- `web/Dockerfile` copies `packages/chess-core`. Docs: ARCHITECTURE, glossary, ADR 0011 follow-up, phase-c-decisions, design-notes, chess-core README, CLAUDE.md lesson.

## In progress (exact stopping point)
- None. Phone run done and recorded in the ADR 0011 follow-up: 43 s partial, 88 s total, 699 engine moves, 0 failed. About 1,450 moves would take about 90 s and 180 s. C4b goes before C5.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- 1A, 2A, 3B (`german11`), 4A. Size rule fired at about 720 lines. The two-pass experiment moved to C4b (`feat/engine-two-pass`).
- 51 % of engine moves need the second search, so about 1.5 searches per user move.

## Files changed
- Created: `packages/chess-core/src/analysis-jobs{,.test}.ts`, `web/lib/engine/pool{,.test}.ts`, `web/e2e/lab-run.spec.ts`
- Moved: `web/app/lab/{uci,uci.test,engine}.ts` to `web/lib/engine/`. Deleted: `web/app/lab/{bench,positions}{,.test}.ts`, `web/e2e/lab-bench.spec.ts`
- Changed: `web/app/lab/{games.ts,lab-client.tsx,page.tsx}`, `web/{package.json,next.config.ts,Dockerfile,playwright.config.ts}`, `package-lock.json`, docs listed above

## Open problems / failing tests
- No failing tests. chess-core Vitest 36 passed. Web Vitest 29 passed. Lint, typecheck, Prettier, pre-commit clean. Laptop lab-run passed (5.7 min).
- Laptop time (325 s) is not a speed result. Another process kept 2 of 4 cores busy.
- Issues logged: size rule split, HeadlessChrome 404, existing dev server on 192.168.1.5, laptop CPU contention.

## Next step (first thing the next session does)
1. Cowork reviews PR #21. Shrish merges with Squash and merge.
2. Plan C4b (feat/engine-two-pass) with /pickup in plan mode, before C5: shallow pass on every move, then 50,000 nodes where the eval drops. Target: about 1,450 moves inside 60 s partial and 150 s total.
