# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G2a3, relations in TypeScript (plan `plans/g2a3-relations-ts.md`).
- Branch: feat/relations-ts, in its PR. Earlier: #158 (G2a1) and #159 (G2a2) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `packages/chess-core/src/relations.ts`: TS port of `relations.py`, exported from `src/index.ts`.
- `fixtures/relations.json`: 33 cases. Python and TS suites both assert it.
- G2a2 (#159): fact claims, agreement per kind. hanging 80.0% and saves 98.0% held.
- Docs: server engine fallback recorded as a pending decision after F12 (architecture-stack-and-costs.md).

## In progress (exact stopping point)
- None. G2a is complete. G2b (tablebase) is next.

## Decisions made
- Hanging and saves are not stated until G2e retries them with threat reasons.

## Open problems / failing tests
- No failing tests.

## Tests
- chess-core TS 242, chess-core-py 387 pass. tsc, eslint, prettier, ruff and mypy clean.

## Next step (first thing the next session does)
1. G2b: tablebase facts (design doc section 10).
2. Then an H session (H2 noise floor and power on the attempts data), then G2c.
