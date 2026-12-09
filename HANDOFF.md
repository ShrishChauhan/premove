# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-09
- Task: G2b, tablebase facts and judge (plan `plans/g2b-coach-tablebase.md`).
- Branch: feat/coach-tablebase, in its PR. G2a (#158 to #160) merged.
- Phase F is on hold (no budget phones). G and H follow the design doc section 10 order.

## Done
- `premove_chess/tablebase.py`: outcomes, protocol, `DictTablebase`, range check.
- Facts: exact eval wording and a `result` fact when a tablebase is passed.
- Judge: tablebase decides eval claims in range. New `result` claim type. Prompts v5.
- `premove_ml/tablebase.py`: Lichess client with a JSON cache. Uses the .org host (.ovh fails TLS on this network).
- Golden claims 22 and 30 settle offline. Agreement v5: all stated kinds 100%.

## In progress (exact stopping point)
- None.

## Decisions made
- Cursed wins and blessed losses count as draws.
- The API and browser do not probe the tablebase yet. G3 wires it into chat.

## Open problems / failing tests
- No failing tests.

## Tests
- chess-core-py 395, ml 426 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. H session: H2 noise floor and power on the attempts data.
2. Then G2c (pairwise probes).
