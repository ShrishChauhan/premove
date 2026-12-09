# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G2a1, the rest of the relation map in Python (plan `plans/g2a1-relation-map.md`).
- Branch: feat/coach-relation-map, in its PR. Earlier: #156 (G1a) and #157 (G1b) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `relations.py`: `forks`, `skewers`, `batteries`, `sole_defenders`, `overloaded`, `blocks`. Mirror suite.
- `coach_facts`: reason facts for relations the move creates. `TACTIC_REASONS` lists the tactic kinds.
- Judge: six claim types, checked with python-chess attacks only. Prompts v4.

## In progress (exact stopping point)
- None. G2a2 and G2a3 are next.

## Decisions made
- G2a split: G2a1 Python, G2a2 agreement per kind and the hanging rule, G2a3 TS port.

## Open problems / failing tests
- No failing tests. Hanging facts disagree with the deep capture line in 4 of 37 claims. See `plans/g2a-inputs-from-g1b.md`.

## Tests
- chess-core 350, ml 403, API coach 46 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. G2a2 (`feat/coach-agreement`): map each fact to a typed claim in code, verify it, report agreement per kind on the v1 and v2 eval positions. Apply the hanging rule. Kinds under 98% do not ship.
2. G2a3: TS port of the relations with shared fixtures. Then G2b, then an H session.
