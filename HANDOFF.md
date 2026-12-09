# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G1b, two-depth coach facts and the Lichess eval DB (plan `plans/g1b-coach-depth-facts.md`).
- Branch: feat/coach-depth-facts, in its PR. Earlier: #156 (G1a) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `coach_facts.facts(..., deep=)`: engine facts only when two depths agree. The API passes no deep oracle yet.
- `premove_ml/cloud_eval.py`: Lichess cloud eval oracle with engine fallback, EPD cache, hit rate by ply.
- `coach_eval`: `--arms template`, `--deep-nodes`, `--no-cloud`. Score handles one arm.
- Run: template arm on E7 pairs 2.6% (1.5% to 4.0%). Gate (under 9.5%) passes. MLflow 875932c3fce44867b31c2b3f51e07c64.

## In progress (exact stopping point)
- None. G1 is complete.

## Decisions made
- The browser second depth for product facts lands in G2c, with the probes.
- Cloud eval DB hits only in openings (12 of 15 before ply 20, 1 of 174 after).

## Open problems / failing tests
- No failing tests. 4 hanging claims fail the deep capture line (issues log, carried to G2a).
- Groq: 151k judge tokens used on 2026-12-09. Next judge run waits for the daily reset.

## Tests
- chess-core 324, ml 384, API coach 46 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. G2a (`feat/coach-relations-map`): rest of the relation map in TS and Python, judge claim types, verifier agreement per kind.
2. Then G2b (tablebase), then an H session (H2 noise floor and power).
