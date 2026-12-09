# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G1a, legal hanging, pin and discovered facts (plan `plans/g1a-coach-relations.md`).
- Branch: feat/coach-relations, in its PR. Earlier: #154 (G0 card) and #155 (coach design docs) merged.
- Phase F is on hold (no budget phones). G and H go ahead in the order of the design doc section 10.

## Done
- `premove_chess/relations.py`: SEE, `hanging`, `threatened`, `pins`, `discovered`, legal moves only.
- `coach_facts`: hanging facts only for the side not to move. New `pin` and `discovered` reason facts. Mirror suite.
- Judge (`coach_claims`): independent hanging check by capture line, `pin` and `discovered` claim types. Prompts v3.
- Golden cases: `ml/tests/fixtures/coach-golden-v2.json`. Claim 5 now incorrect.

## In progress (exact stopping point)
- None.

## Decisions made
- `board_tags.hanging_pieces` stays unchanged, so E-phase labels and features do not move.
- TS port of the relations waits for G2a.

## Open problems / failing tests
- No failing tests. API DB tests need Postgres locally. CI runs them.

## Tests
- chess-core 318, ml 374, API coach 46 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. Plan G1b (`feat/coach-depth-facts`): two-depth agreement for engine facts, Lichess cloud eval lookup with hit rate by ply, template-arm rerun on the E7 pairs (gate below 9.5%).
2. Then G2a, G2b, then an H session (H2 noise floor).
