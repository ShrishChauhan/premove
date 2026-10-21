# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-22
- Task: Session C4b (two-pass experiment), plan plans/start-phase-c-session-memoized-locket.md
- Branch: feat/engine-two-pass
- Status: built. PR #22 open (https://github.com/ShrishChauhan/premove/pull/22), CI run 39659467567 green. Phone run pending.

## Done
- `web/app/lab/two-pass.ts`: `winChance`, `moverDrop`, `simulateTwoPass`, `ERROR_LEVELS` (5, 10, 15), `FLAG_THRESHOLDS` (1, 2, 3, 5), `MIN_CONFIDENT_ERRORS = 20`. Tests in `two-pass.test.ts` (14).
- `web/app/lab/lab-client.tsx`: `runPool`, "Ignore Lichess evals" box, "Run two-pass experiment" (5,000 then 10,000 nodes). JSON: `ignoreLichess`, `shallowRuns`, `passes`, `twoPass`.
- `web/e2e/lab-run.spec.ts`: runs the experiment. `LAB_IGNORE_LICHESS=1` ticks the box.
- Laptop run, `thibault`, 1,402 moves: 10,000 nodes at threshold 2 flags 31 %. Recall 92 / 97 / 98 %. Projected 68 s partial, 138 s total, from 118 s and 253 s.
- Docs: ADR 0011 C4b follow-up, phase-c-decisions (C4b row, result line), design-notes, glossary, issues log.

## In progress (exact stopping point)
- Plan step 6: phone run by Shrish. Steps are in the PR #22 body. Then put the phone table in ADR 0011 "### Phone" (now "Pending").

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- 1 C (`thibault`, Lichess evals ignored), 2 A (recall 98 / 95 / 90 %, 60 s and 150 s on the phone), 3 A (projection).
- Review changes applied: error counts and low confidence, pass order in JSON, phone steps in PR body.

## Files changed
- Created: `web/app/lab/two-pass{,.test}.ts`
- Changed: `web/app/lab/lab-client.tsx`, `web/e2e/lab-run.spec.ts`, docs listed above, CLAUDE.md lesson

## Open problems / failing tests
- No failing tests. Web Vitest 43 passed. chess-core Vitest 36 passed. Lint, typecheck, Prettier, pre-commit clean. Laptop lab-run passed (7.2 min).
- Laptop busy again (a `claude` process about 0.8 core). Laptop times are a note only.
- Issues logged: laptop contention, phone run pending.

## Next step (first thing the next session does)
1. Shrish runs the phone steps in PR #22 and pastes the JSON. Add the phone table to ADR 0011 on `feat/engine-two-pass`.
2. Cowork reviews PR #22. Shrish merges with Squash and merge.
3. If the phone meets Decision 2 A: plan the adoption session (two-pass in `pool.ts`, new ADR) before C5. If not, choose from the ADR options.
