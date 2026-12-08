# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-08
- Task: H0 data card (plans `plans/h0-implicit-attempts.md`, `plans/h0b-implicit-attempts.md`). H0 is done.
- Branch: feat/implicit-attempts-card, in its PR. Earlier: #146 to #151 merged.
- Phase F is on hold (no budget phones). G and H go ahead.

## Done
- `ml/model-cards/implicit-attempts.md`: 60,245 attempts from 4,973 players, found rates per band and theme.
- `ml/model-cards/dump-positions.md`: v2 counts for 2026-10 and 2026-11.
- Glossary "Implicit attempt". `docs/product/ml-plan.md` component 5.
- Data on the laptop: `ml/data/dumps/positions-v2/2026-10` and `2026-11`, `ml/data/attempts/attempts-v1/2026-10`.

## In progress (exact stopping point)
- G0: coach eval v2 test run at 71 of 100 pairs (`ml/data/coach-eval/run-v2-test-pairs-v2.json`). One Groq chunk left.
- G1 waits for the G0 card (coach-eval freeze rule in the coach gateway plan).

## Decisions made
- None beyond the H0 plans.

## Open problems / failing tests
- No failing tests. Issues: none.
- Laptop RAM sat near 0.7 GB free during fetches. Run one heavy job at a time.

## Tests
- Docs only in this PR. `pytest ml/tests` passed on #151.

## Next step (first thing the next session does)
1. G0: `uv run --package premove-ml python -m premove_ml.coach_eval run --split test --pairs v2 --min-interval 2 --max-tokens 180000`. Then score, hand audit and card v2 (PR 3b plan).
2. H2: attempts on 2026-11 (`implicit_attempts --month 2026-11`), then the noise and power study.
3. G1 after the G0 card.
