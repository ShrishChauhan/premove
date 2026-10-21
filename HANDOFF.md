# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-22
- Task: Session C4c (two-pass in the pool), plan plans/start-phase-c-session-jazzy-gadget.md
- Branch: feat/two-pass-pool
- Status: done. PR #23 open (https://github.com/ShrishChauhan/premove/pull/23). CI green.

## Done
- `packages/chess-core/src/win-chance.ts`: `winChance`, `moverDrop(fenBefore, evalBefore, evalAfter)`. Tests in `win-chance.test.ts`.
- `web/lib/engine/pool.ts`: `TwoPass` type, `TWO_PASS` (10,000 nodes, threshold 1), `PoolOptions.twoPass`, `MoveAnalysis.pass` and `shallowMs`, private `analyzeTwoPass`. 6 new tests in `pool.test.ts`.
- `/lab`: "Two-pass" box (ticked by default). JSON: `twoPass`, `flaggedShare`, `partialFlaggedShare`, `shallowSeconds`. C4b experiment and `web/app/lab/two-pass{,.test}.ts` deleted (kept in 2fedbee).
- `web/e2e/lab-run.spec.ts`: one run. `LAB_ONE_PASS=1` unticks two-pass.
- Phone (Samsung F55), `thibault`, 1,408 moves: 43.7 s partial, 108.3 s total, 38.3 % flagged, 0 failed. Fetch 9.6 s.
- Docs: ADR 0012 (new), ADR 0011 pointer, ADR index, phase-c-decisions (C4c row, result), design-notes, glossary.

## In progress (exact stopping point)
- None.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- 1 A (chess-core), 2 A (experiment removed), 3 A (one cool-phone run), 4 A (record a miss, no tuning).
- Review changes applied: game-20 partial test, `partialFlaggedShare`, ADR 0012 names `TWO_PASS`.

## Files changed
- Created: `packages/chess-core/src/win-chance{,.test}.ts`, `docs/explanation/decisions/0012-two-pass-engine-analysis.md`
- Changed: `packages/chess-core/src/index.ts`, `web/lib/engine/pool{,.test}.ts`, `web/app/lab/lab-client.tsx`, `web/e2e/lab-run.spec.ts`, docs above
- Deleted: `web/app/lab/two-pass{,.test}.ts`

## Open problems / failing tests
- No failing tests. chess-core Vitest 47 passed. Web Vitest 35 passed. Typecheck, lint, Prettier, pre-commit clean.
- `npm run typecheck --workspaces` fails: `packages/api-client` has no typecheck script. Checks run per workspace.
- Laptop CPU at about 82 % (a `claude` process). Laptop run 149 s and 224 s is a note only.
- Issues logged: laptop contention, workspaces typecheck, slow fetch.

## Next step (first thing the next session does)
1. Cowork reviews PR #23. Shrish merges with Squash and merge.
2. Plan C5 (feat/move-tags). Check whether shallow MultiPV 2 lines on unflagged moves serve critical vs obvious.
