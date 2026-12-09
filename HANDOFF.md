# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G2d2, plan arm in the coach eval (plan `plans/g2d2-coach-plan-arm.md`).
- Branch: feat/coach-plan-arm, in its PR. G2d1 (#165) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `coach_eval`: `RUN_ARMS` (all, template, plan), `_plan_arm`, `template_item_share`. Prompts v6.
- Dry run on 3 pairs passes.

## In progress (exact stopping point)
- Groq run of the plan arm: about 360,000 tokens, over the 200,000 daily cap. Run it with `--max-tokens 180000` on two days. It resumes.
- G2c phone timing: Shrish opens /lab/probes on his phone.

## Decisions made
- The API switches to the plan (G2d3) only if the plan arm is not worse than the template arm.

## Open problems / failing tests
- No failing tests.

## Tests
- ml 435 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. H3 session (the next H in the order) while the token budget refills.
2. Then the G2d2 run: `coach_eval run --split test --arms plan --max-tokens 180000`, then `score --arms plan`.
