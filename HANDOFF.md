# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-22
- Task: Session C6 (move facts, rates, noise floor), plan plans/start-phase-c-session-zany-moler.md
- Branch: feat/report-model
- Status: done. PR #26 open (https://github.com/ShrishChauhan/premove/pull/26). CI green (docker rerun after a Docker Hub 502).

## Done
- `packages/chess-core/src/report-facts.ts`: `AnalyzedMove`, `MoveFacts`, `Motif`, `moveFacts(game, job, analysis)`. Missed mate grades at least mistake. Motifs only on inaccuracies or worse.
- `packages/chess-core/src/report-rates.ts`: `MIN_SAMPLE = 20`, `rate`, `criticalityRates` (critical share, rushed critical, slow flexible).
- `fixtures/report-facts.json`: 13 hand-checked cases. `report-rates.test.ts`: 7 tests.
- `web/lib/engine/pool.ts`: `MoveAnalysis = AnalyzedMove & timing fields`. `web/app/lab/lab-client.tsx` and `e2e/lab-run.spec.ts`: `LAB_NOISE=1`, "Reverse game order" box.
- ADR 0012 "Follow-up (C6)": two full runs agree on about 79 % of labels. All six card rates pass. Two-pass lines stay.
- Review changes 1 to 3 applied (reverse order for run B, `total` in the rate table, hash-clearing option line).

## In progress (exact stopping point)
- None.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- 1 A (3 points or the A to B gap), 2 A (no pool change on fail), 3 A (`MIN_SAMPLE` 20), 4 A (missed mate at least mistake), 5 A (`thibault`, `german11`).
- C6 row split into C6 and C6a in phase-c-decisions.

## Files changed
- Created: chess-core `src/report-facts{,.test}.ts`, `src/report-rates{,.test}.ts`, `fixtures/report-facts.json`, the plan file.
- Changed: chess-core `index.ts`, `test-fixtures.ts`, `README.md`, `fixtures/README.md`. Web `pool.ts`, `lab-client.tsx`, `lab-run.spec.ts`. Docs: ADR 0012, phase-c-decisions, glossary, add-a-tag, issues-log, session-log, design-notes.

## Open problems / failing tests
- No failing tests. chess-core Vitest 153 passed. Web Vitest 35 passed. Typecheck, lint, Prettier exit 0 in all workspaces. Lab noise runs passed for both users.
- Issues logged: diff 626 lines (about 516 without the plan). `german11` rushed critical differs 4.5 points between two full runs (20 to 26 positions).
- `german11` export parsed 36 of 50 games. The spec counts skipped games, so it passes.

## Next step (first thing the next session does)
1. Cowork reviews PR #26. Shrish merges with Squash and merge.
2. Plan C6a (feat/report-cards): five card data objects from `moveFacts`, biggest-leak position choice, golden report. Settle the 3 self-rating questions.
