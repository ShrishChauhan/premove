# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G2d1, answer plan and sentence check v2 (plan `plans/g2d1-coach-answer-plan.md`).
- Branch: feat/coach-answer-plan, in its PR. G2c (#163, #164) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `Fact.impact` for engine facts. `premove_chess/coach_plan.py`: impact, `answer_plan`, `PLAN_PROMPT`, `plan_check`.
- `coach_check.supported`: the v1 sentence rule, shared by both checks.
- Peek on 40 eval pairs: 35 plans of 4 items, 3 unclear.

## In progress (exact stopping point)
- G2c phone timing: Shrish opens /lab/probes on his phone.

## Decisions made
- Plan: move, quality and best first. Reasons by impact until 80% of the largest stake, at most 4 items besides the move.
- The HELD_KINDS gate is the light calibration. Full conformal calibration is G2f.

## Open problems / failing tests
- No failing tests.

## Tests
- chess-core-py 403, ml 433, API coach 58 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. G2d2: plan arm in `coach_eval` (plan prompt, plan check, fallback rate), Groq rerun of the plan and template arms, then switch the API gateway to the plan.
2. Then an H session (H3).
