# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G2a2, agreement per fact kind and the hanging rule (plan `plans/g2a2-coach-agreement.md`).
- Branch: feat/coach-agreement, in its PR. Earlier: #158 (G2a1) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `Fact.claim`: the typed claim the judge would extract, on relation and reason facts.
- Hanging rule: after-move hanging only when the engine reply takes the piece.
- `premove_ml/coach_agreement.py`: verifies every fact claim with no LLM. 210 positions, 11 minutes.
- Result: 12 kinds at 100%. Held (`HELD_KINDS`): hanging 80.0%, saves 98.0%.
- Docs: server engine fallback recorded as a pending decision after F12 (architecture-stack-and-costs.md).

## In progress (exact stopping point)
- None. G2a3 (TS port) is next.

## Decisions made
- Hanging and saves are not stated until G2e retries them with threat reasons.

## Open problems / failing tests
- No failing tests.

## Tests
- chess-core 354, ml 405, API coach 46 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. G2a3 (`feat/relations-ts`): port `relations.py` to `packages/chess-core/src/relations.ts`, with shared fixtures in `packages/chess-core/fixtures/relations.json` read by both test suites.
2. Then G2b (tablebase), then an H session (H2 noise floor and power).
