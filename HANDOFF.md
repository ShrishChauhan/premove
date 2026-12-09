# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: H1a, learner models on implicit attempts (plan `plans/h1a-learner-models.md`).
- Branch: feat/learner-models, in its PR. G2d2 (#166) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `premove_ml/learner_models.py`: rating-only logistic, single and multi-concept Elo, forgetting curves.
- Card `ml/model-cards/learner-models.md`. November AUC 0.647 to 0.655, calibration error under 1 point. Gate missed on AUC.

## In progress (exact stopping point)
- G2d2 Groq run: `coach_eval run --split test --arms plan --max-tokens 180000` on two days, then `score --arms plan`.
- G2c phone timing: Shrish opens /lab/probes on his phone.

## Decisions made
- Start the planner with single-concept Elo. Item difficulty is the missing term (H4).
- Implicit attempts show no forgetting. FSRS needs real reviews.

## Open problems / failing tests
- No failing tests.

## Tests
- ml learner tests 4 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. G2d2 Groq run when the daily budget refills.
2. Then G2e per the design doc order.
