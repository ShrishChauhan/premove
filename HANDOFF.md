# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-21
- Task: Session C2 (engine spike), plan plans/start-phase-c-session-lazy-locket.md
- Branch: feat/engine-spike
- Status: done. PR #19 open (https://github.com/ShrishChauhan/premove/pull/19), CI green, awaiting Cowork merge review.

## Done
- `web/app/lab/`: `uci.ts` (`parseInfo`, `parseBestMove`), `positions.ts` (`userPositions`), `games.ts` (`fetchGames`), `engine.ts` (`startEngine`, 120 s timeout), `bench.ts` (`summarize`, `agreement`, `runBench`), `page.tsx` (`notFound()` in production), `lab-client.tsx`.
- `web/e2e/lab-bench.spec.ts`: opt-in bench (`LAB_BENCH=1`). `web/playwright.config.ts` starts only `npm run dev` in that mode.
- `web/scripts/copy-engine.mjs` and `engine:copy`, `predev`, `prebuild` scripts. `web/public/engine/` is gitignored except README.md.
- ADR 0011 (status proposed): `stockfish` 19.0.1 lite single build, 50,000 nodes, MultiPV 2, 4 workers. CORS confirmed.
- Phone (Galaxy F55): 13.2 pos/s at 4 workers. A full report takes 98 to 151 s. ADR recommends partial results after 20 games.
- Review changes 1 to 6 applied. Decisions 1A, 2A, 3A, 4 yes accepted.
- Out of plan: `require_serial: true` on the Vale hook (CI race, also broke main after C1). `web/AGENTS.md` gitignored.

## In progress (exact stopping point)
- None. Waiting on Cowork review of `git diff main...feat/engine-spike`.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- Full 99 MB build rejected for download size. `stockfish-web` not measured, stays the fallback.
- Time budget sized for users with no Lichess evals (about 1,450 positions).

## Files changed
- Created: `web/app/lab/*` (10 files), `web/e2e/lab-bench.spec.ts`, `web/scripts/copy-engine.mjs`, `web/public/engine/README.md`, `docs/explanation/decisions/0011-stockfish-lite-single-engine.md`
- Changed: `web/package.json`, `package-lock.json`, `.gitignore`, `.pre-commit-config.yaml`, `web/{playwright.config.ts,eslint.config.mjs,.prettierignore,README.md}`, ADR 0004 and index, `docs/product/{architecture-stack-and-costs,phase-c-decisions,design-notes}.md`, `docs/reference/{versions,glossary}.md`, `docs/process/{issues-log,session-log}.md`, CLAUDE.md

## Open problems / failing tests
- No failing tests. Vitest: 22 passed. Lint, typecheck, Prettier clean. Build passes. Bench: 1 passed (14.1 min). CI run 39615828718: all jobs green.
- `app/page.test.tsx` timed out once under low memory (712 MB free). It passes alone and in reruns.
- Issues logged: diff size (about 600 code lines), AGENTS.md, Vale race, DevTools throttle, curl user agent, depth 18 reference.

## Next step (first thing the next session does)
1. Cowork reviews PR #19. Shrish accepts ADR 0011 (partial results after 20 games) and merges with Squash and merge.
2. Start C3 (feat/chess-core) with /pickup in plan mode.
