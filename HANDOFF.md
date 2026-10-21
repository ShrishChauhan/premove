# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-22
- Task: Session C5 (move tags, engine and clock), plan plans/start-phase-c-session-parallel-ladybug.md
- Branch: feat/move-tags
- Status: done. PR #24 open (https://github.com/ShrishChauhan/premove/pull/24). CI green.

## Done
- `packages/chess-core/src/move-tags.ts`: `errorClass`, `phase`, `criticality` (critical, normal, flexible, forced), `timeUse` (rushed-critical, slow-flexible), threshold constants.
- `packages/chess-core/src/clock.ts`: `timeSpentCs`, `timeLeftCs`, `clockBucket`, `moveBudgetCs`, `CLOCK_BUCKET_LIMITS_S`.
- `fixtures/move-tags.json`: 57 hand-checked cases. `src/test-fixtures.ts` loads them for `clock.test.ts` and `move-tags.test.ts`.
- `Line` type moved into chess-core. `web/lib/engine/pool.ts` re-exports it.
- `/lab`: one-pass then two-pass gives `run.criticality`. `LAB_COMPARE=1` in `web/e2e/lab-run.spec.ts` writes `test-results/lab-critical.json`.
- api-client `typecheck` script plus `typescript` devDependency. CI typechecks api-client.
- Laptop, `thibault`, 858 shallow moves: critical precision 88.6 %, recall 84.2 % (139 critical). The 90 % bar fails. Recorded in ADR 0012, no tuning.
- Docs: ADR 0012 follow-up, glossary, coaching-and-curriculum, phase-c-decisions (C5 row, C5b row, result), design-notes, READMEs.

## In progress (exact stopping point)
- None.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- 1 A (split C5 and C5b), 2 A (measure), 3 numbers accepted, 4 A (ply 20 fallback), 5 A (time left before the move).
- Review change 1: "flexible" replaces "obvious". C5b reserves "obvious" for easy critical moves.

## Files changed
- Created: `packages/chess-core/src/{clock,move-tags}{,.test}.ts`, `src/test-fixtures.ts`, `fixtures/move-tags.json`
- Changed: chess-core `types.ts`, `index.ts`, READMEs. `web/lib/engine/pool.ts`, `web/app/lab/lab-client.tsx`, `web/e2e/lab-run.spec.ts`. api-client `package.json`, `package-lock.json`, `.github/workflows/ci.yml`. Docs above.

## Open problems / failing tests
- No failing tests. chess-core Vitest 104 passed. Web Vitest 35 passed. `npm run typecheck --workspaces` exit 0. Lint, Prettier, pre-commit clean.
- Criticality from shallow lines fails the bar. C6 must pick a fix before a card uses criticality or slow-flexible.
- Issues logged: criticality bar, hash noise question, first-move increment, test-fixtures.ts, web Vitest under load, mate-score compression.

## Next step (first thing the next session does)
1. Cowork reviews PR #24. Shrish merges with Squash and merge.
2. Plan C5b (feat/board-tags): center, hanging piece, missed capture, obvious vs critical, `docs/how-to/add-a-tag.md`.
