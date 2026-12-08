# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G0, coach eval card v2 (coach gateway PR 3b, plan `plans/jiggly-stargazing-parnas-of-be73d6dd-daeb-446f-85e3-b332e8ea1148.md`).
- Branch: feat/coach-eval-card, in its PR. Earlier: #152 (H0 card) and #153 (audit page) merged.
- Phase F is on hold (no budget phones). G and H go ahead.

## Done
- `ml/model-cards/coach-eval.md` v2: gate fails, grounded_post 5.4%, template 4.1%, raw 63.3%. Errors by type. Audit 83% agreement.
- Docs: phase-e-decisions carried list, coach-and-scale-design section 4, issues-log, design-notes.
- H2 data: attempts for 2026-10 (60,245) and 2026-11 (58,416) in `ml/data/attempts/attempts-v1/`.
- G1 inputs: `plans/g1-inputs-from-g0-audit.md` (hanging ignores pins, depth errors, false reasons).

## In progress (exact stopping point)
- None. The coach-eval freeze rule ends with this card, so G1 may change coach_facts and coach_check.

## Decisions made
- Completeness audit skipped: not part of the gate (Shrish questioned its value, 2026-12-08).

## Open problems / failing tests
- No failing tests.
- Issues: three G0 lines added to docs/process/issues-log.md.

## Tests
- Docs only. Reproduce commands answer --help.

## Next step (first thing the next session does)
1. Plan G1 (`feat/coach-depth-facts`) from the plan row and `plans/g1-inputs-from-g0-audit.md`. Tests first.
2. Then H2 (noise floor and power) on both attempt months.
