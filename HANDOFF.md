# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-22
- Task: Session E7 (coach eval), plan plans/start-session-e7-from-abundant-rivest.md
- Branches: feat/coach-eval (PR #64, code), feat/coach-eval-card (PR #65, ready, base #64)
- Status: done. Waiting for Cowork review of #64, then #65.

## Done
- Test run 100 of 100 pairs. `coach_eval score`, `audit`, `audit-score` run. MLflow run `e2aac0ca8a774ae6bc728097d7535520`.
- Incorrect claims: raw 57.2%, grounded_pre and grounded_post 10.8%, template 9.5%. Gap 39.6 to 53.3 points, a lower bound.
- Hand audit: 72% as scored, 93% at claim level. Missed claims: raw 12, grounded 1.
- Noise test failed 3 of 5 rules. Shrish skipped the $5 run.
- Card `ml/model-cards/coach-eval.md`. Lines in phase-e-decisions.md, ml-plan.md section 4, design-notes.md (Nov 22).

## In progress (exact stopping point)
- None. PR #65 marked ready. CI was running at handoff.

## Decisions made
- Free-tier result stands. A paid judge would not fix engine-depth errors.

## Open problems / failing tests
- No failing tests.
- Issues this session: see docs/process/issues-log.md (2026-11-22, Session E7 lines).

## Follow-ups
1. Facts engine depth for the D-phase coach. 10k vs 100k nodes causes most grounded and template errors.
2. Claim types for reasoning sentences. Current types cannot express why a move is good.
3. Group audit rows by position in `coach_eval.write_audit`.

## Tests
- `uv run pytest ml/tests -q`: 320 passed. No code changed this session.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/coach-eval`, then #65. Shrish merges #64 first, then #65.
2. Then the phase E wrap-up from docs/product/roadmap.md.
