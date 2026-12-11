# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-11
- Task: G2e1, threat and prevention facts and certified reasons (plan `plans/g2e1-coach-reasons.md`).
- Branch: feat/coach-reasons, in its PR. H1b (#168) merged from a parallel stream.
- Shrish asked for parallel streams (Dec 11). Stream A: the coach chain in this checkout. Stream B: independent rows in their own worktrees.
- Phase F is on hold (no budget phones). G4 and G6 to G13 wait for the soft launch cut line.

## Done
- `premove_chess/coach_why.py`: null-move threat and prevention probes, both depths, capture or check threats only.
- `Fact.because` and `CERTAIN_KINDS`. Sentence check v2 lets a reason word stand only on a certified fact. Plan listing marks them. Prompts v7.
- Agreement v7: threat 100% (45). prevents 97.1% (67 of 69), so it joins `HELD_KINDS`. A held probe certifies nothing.

## In progress (exact stopping point)
- G2d2 Groq run: 53 of 100 pairs done under prompts v6. Resume on prompts v6 code: `git switch --detach 2e57ca4`, then `coach_eval run --split test --arms plan --max-tokens 180000`, then `score --arms plan`, then switch back.
- G2c phone timing: Shrish opens /lab/probes on his phone.

## Decisions made
- Quiet threats are not stated: 4 of 6 judge misses were quiet moves.
- Refutation needs a forbid probe. It moves to G2e2 with the browser probe positions.

## Open problems / failing tests
- No failing tests.

## Tests
- chess-core-py 415, ml 447, API coach 58 pass. ruff and mypy clean.

## Next step (first thing the next session does)
1. Finish the G2d2 run when the Groq budget resets, then G2d3.
2. G2e2: browser null-move positions and their lines on the coach request, forbid probes for refutation.
