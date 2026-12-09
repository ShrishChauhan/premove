# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: H2, transfer noise floor and power (plan `plans/h2-transfer-noise.md`).
- Branch: feat/transfer-noise, in its PR. G2b (#161) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `premove_ml/transfer_noise.py`: weekly rates, noise floor, power, placebo, CUPED. Report `ml/data/transfer/transfer-noise-v1.json`.
- Card `ml/model-cards/transfer-noise.md`. One user cannot prove transfer in 8 weeks. Cohorts of 500 per arm can.

## In progress (exact stopping point)
- None.

## Decisions made
- Recommended, not applied: per-user transfer text reports direction and sample only. No CUPED.
- The D7 thresholds are not changed here. A product session applies the card.

## Open problems / failing tests
- No failing tests.

## Tests
- ml 433 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. G2c (pairwise probes, design doc section 10).
2. Then G2d, then an H session (H3).
