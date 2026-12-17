# Plan: c9 PR C, the two-futures reveal

- Status: approved (build thread, self-reviewed, no Cowork step). Gate and sample fixed before the run.
- Source: PR C in `plans/research-c9-lesson-structures.md`. Needs c8, which passed its noise and read gates.
- Branch `feat/two-futures` from main.
- Read first: `plans/research-c8-slow-slides.md` (results), `premove_chess/slides.py`, `premove_ml/slide_audit.py`.

## Why
- A tactical item reveals the refutation. A positional mistake has no refutation to show. Right after the move, both boards look alike.
- c8 found slides are real and positional in 27 of 30 reads. Detectors named only 6 of 30, so a reveal cannot lean on a concept name.
- The reveal plays both futures forward until the difference shows on the board. The user sees what the quiet move changed.

## The reveal
- Start: the position before the slide's worst own move (the largest drop, `Slide.worst_ply`).
- Best future: the engine's best line from the start, 6 plies.
- Played future: the played move, then the engine's best line for both sides, 6 plies in all.
- Visible gap: each board along both lines gets a depth 1 eval, as the mover's win chance. Depth 1 sees the board and the captures, not deep plans. A gap at depth 1 has become visible.
  - Depth 12 cannot serve here. Along its own best line its eval stays flat, so the gap equals the drop from ply 1.
- Stop at the first ply where either holds:
  1. Gap: the best future's depth 1 win chance beats the played future's by 5 points or more.
  2. Finding: a detector finding (`slides.findings`) sits on one board and not the other. Open diagonals are left out, since every bishop move changes them.
- Otherwise stop at 6 plies, or at the shorter line's end.
- Output: stop ply and reason, the gap, the findings only in each future, the mover's material in the best future minus the played one, and the threats only in each future (`relations.threatened`, both colours).

## The pure function (tests first)
- `packages/chess-core-py/src/premove_chess/two_futures.py`: `reveal(fen, best, played) -> Reveal`. Each future holds UCI moves and depth 1 win chances, one per ply. No engine call inside, so the TS port stays pure.
- `packages/chess-core-py/tests/test_two_futures.py`: a gap stop, a finding stop, no stop, a gap that favours the played line, unequal line lengths, a material change, a diagonal-only change, a threat, mismatched lengths raise.

## Offline gate (fixed before the run)
- Script: `ml/src/premove_ml/two_futures_audit.py`. It reuses the slide audit's loader, sampling and band split. Bands 1200 and 1600, 15 slides each, one per game.
- Fresh sample: bucket 14, seed 14. Buckets 6 to 13 went to earlier rounds, so no game repeats.
- Engine: the product Stockfish build in Node, depth 12 for lines, depth 1 for gaps, 2 workers.
- When the best line starts with the played move, the second MultiPV line is the best future.
- Each row holds the start FEN, the played and best moves, both lines in SAN, the depth 1 win chances, the reveal and both boards at the stop ply.
- Claude reads 30 reveals on the board. A reveal agrees when its stop ply shows one of these, and the change favours the best future:
  - Detector finding: a listed finding is true on the board and the lines' moves made it.
  - Material change: the mover's material differs by a pawn or more, and no recapture is pending on the next ply.
  - New threat: a piece that the other side wins in one future and not the other.
- A reveal that stops at 6 with none of these disagrees. So does one whose only change favours the played future.
- Gate: 24 of 30 agree. Per-reason rates are reported, not gated.
- Pass: keep the function. Plan the TS port in `packages/chess-core` and the reveal step in the session player as the next PR. No UI here.
- Fail: record the result and miss reasons here. Recommend a next step.

## Steps
1. Tests, then `two_futures.py`.
2. `ml/tests/test_two_futures_audit.py`: line building and the row shape on a fake engine.
3. `two_futures_audit.py`. Run 30 rows, then read them.
4. Result section, docs, PR.

## Done means
- `uv run pytest packages/chess-core-py/tests/test_two_futures.py ml/tests/test_two_futures_audit.py ml/tests/test_slide_audit.py -q -p no:cacheprovider`: pass.
- `uv run ruff format --check`, `ruff check`, `mypy ml/src ml/tests packages/chess-core-py`: clean.
- The gate count and 30 verdicts sit in this plan.

## Size
- Function about 90 lines, audit about 130, tests about 170. Under 400.

## Docs
- This plan. `docs/product/design-notes.md` and `docs/process/session-log.md`, one dated line each. `coaching-and-curriculum.md` waits for the UI PR.
- The parallel slide TS port owns `packages/chess-core` and `web`. This PR stays out of both.

## Self-review (docs/process/review-checklist.md)
1. Scope: PR C only. No UI, no TS port, no item mix. Pass.
2. Fixed decisions: the engine gives the lines and evals, detectors give the findings. No LLM decides. Pass.
3. Dependencies: none. Pass.
4. License: own code. Dump positions are CC0. Pass.
5. Security: no endpoint. Pass.
6. Tests: named above, written before the function. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: the TS port and UI wait for the gate. Pass.
10. Plain language: each rule is one sentence. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the run.

## Risks
- Depth 1 can swing in the middle of an exchange. The read counts such a stop as disagree when a recapture is pending.
- A finding can differ for a trivial reason, such as a rook on a half-open file for one ply. The read judges whether it favours the best future.
