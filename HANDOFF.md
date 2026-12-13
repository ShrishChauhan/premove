# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-11
- Task: G2f1, fact calibration and layer ablations (plan `plans/g2f1-coach-calibration.md`).
- Branch: feat/coach-eval-v3, in its PR. G2e3b (#175), H4 (#176) and H5 (#177) merged. G2e1 (#170) merged. Stream B merged H1b (#168), G5a (#169), G5b (#171) and G5c (#172).
- Shrish asked for parallel streams (Dec 11). Stream A: the coach chain in this checkout. Stream B: independent rows in their own worktrees.
- Phase F is on hold (no budget phones). G4 and G6 to G13 wait for the soft launch cut line.

## Done
- `premove_chess/coach_why.py`: null-move threat and prevention probes, both depths, capture or check threats only.
- `Fact.because` and `CERTAIN_KINDS`. Sentence check v2 lets a reason word stand only on a certified fact. Plan listing marks them. Prompts v7.
- Agreement v7: threat 100% (45). prevents 97.1% (67 of 69), so it joins `HELD_KINDS`. A held probe certifies nothing.
- G5d: STS v6 agreement (7th rank passes, open files and outposts fail the 40% gate). Hand labels scored: board rules hold, structures 4 of 10, holes, outposts and files often not meaningful. Next: G5e rule tightening (`plans/g5e-concept-rule-tightening.md`).
- G2f1: pairs v3 (600 calibration, 200 fresh test). Kept facts: 0 errors in 273 on test, bound 1.1%. Held kinds unchanged. Cloud eval falls back on network errors. Calibration rows resume from a checkpoint.
- G2e3b: `web/lib/coach/why.ts` searches the threat and forbid positions. `Engine.analyze` takes `searchMoves`. Prevention positions wait while it is held.
- G2e3a: `ExplainRequest.positions` (6) and `forbids` (2), validated. The API oracle keys rows by position, not move counters. Body cap 8 KiB. Client regenerated.
- G2e2: forbid probe (`analyse_without`) on the engine, dict and cloud oracles. `refutes` facts for mistakes and blunders, judge claim type `refutes`. Agreement v8: refutes 100% (26). Prompts v8.

## In progress (exact stopping point)
- G2d2 Groq run: 53 of 100 pairs done under prompts v6. Resume on prompts v6 code: `git switch --detach 2e57ca4`, then `coach_eval run --split test --arms plan --max-tokens 180000`, then `score --arms plan`, then switch back.
- G2c phone timing: Shrish opens /lab/probes on his phone.

## Decisions made
- Quiet threats are not stated: 4 of 6 judge misses were quiet moves.
- The API gets threat and refutation facts only once the browser sends the probe positions (G2e3).

## Open problems / failing tests
- No failing tests.

## Tests
- chess-core-py 462, ml 450, API coach 58 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. Finish the G2d2 run when the Groq budget resets, then G2d3.
2. G2f2 runs daily at 15:30 IST until pairs-v3-test finishes (plan `plans/g2f2-coach-llm-gate.md`). Do not switch the main checkout's branch during a run. Then score, card, and G2d3. The hand audit waits for Shrish.
