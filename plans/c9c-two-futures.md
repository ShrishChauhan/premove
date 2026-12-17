# Plan: c9 PR C, the two-futures reveal

- Status: built 2026-12-17. Gate fail: 8 of 30. Function and audit only. Gate and sample fixed before the run. Self-reviewed. Build thread, no Cowork step.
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

## Result (2026-12-17)
- Sample: dump positions v2, 2026-11, rapid, bucket 14, seed 14, 400 games per band. 59 of 400 games had a slide at 1200, 90 of 400 at 1600. 15 slides per band, one per game. Under 15 minutes with 2 engines.
- Rows live in `ml/data/two-futures-v1` (gitignored).
- Stops: 14 at a gap, 16 at a finding, none ran to 6 plies. 24 of 30 stopped at ply 1.
- Claude read each reveal on the board: the start, both lines and both boards at the stop ply.

| Gate | Result | Target | Verdict |
|---|---|---|---|
| Visible change that favours the best future | 8 of 30 | 24 of 30 | fail |

| Row | Stop | Read | Reason |
|---|---|---|---|
| 1 | 1, finding | agree | Bxe5 dxe5 leaves a hole on d6 under the e5 pawn |
| 2 | 5, finding | disagree | Piece in transit: f6 counts as a hole once the knight leaves |
| 3 | 1, finding | disagree | c3 makes d3 a hole, and White fills it with d3 next move |
| 4 | 1, finding | disagree | Mixed: doubled c-pawns in both futures. The lost c5 pawn comes later |
| 5 | 1, gap | disagree | Nothing on the board. Bb4+ is a check that c3 answers |
| 6 | 1, finding | agree | Rxe6 removes White's passed e-pawn |
| 7 | 2, gap | disagree | Nothing on the board |
| 8 | 1, gap | disagree | Nothing on the board. Kd7 against Kf8 |
| 9 | 1, finding | disagree | Mid-exchange: axb4 is pending |
| 10 | 1, finding | disagree | Mid-exchange, and the depth 1 gap favours the played move |
| 11 | 1, gap | disagree | Mid-exchange: Qxd4 is pending |
| 12 | 2, finding | agree | Bxc6+ bxc6 doubles and isolates the c-pawns. In the played future b5 hits Ba4 |
| 13 | 1, gap | disagree | Nothing listed. The hanging e5 pawn is a pawn, so the threat rule skips it |
| 14 | 1, gap | agree | Rbe8 takes the open e-file. Re2 follows |
| 15 | 1, finding | disagree | Favours the played future: c5 gives White d6 |
| 16 | 1, gap | disagree | Mixed: holes and outposts swap between c4 and d4 |
| 17 | 1, gap | disagree | Piece in transit: e3 counts as a hole once the queen leaves |
| 18 | 1, gap | disagree | Mid-exchange: dxe4 is answered later |
| 19 | 1, finding | disagree | Favours the played future: the a2 rook stays on the seventh |
| 20 | 2, gap | agree | Nbd7 lets e5 hit the f6 knight |
| 21 | 1, finding | agree | g6 leaves a hole on f6 under the f3 bishop |
| 22 | 1, gap | agree | fxg3 isolates the e4 pawn |
| 23 | 1, gap | disagree | Nothing on the board. Nxf5 comes next |
| 24 | 1, gap | disagree | Favours the played future: a6 hits the b5 knight |
| 25 | 1, finding | disagree | Favours the played future, a trivial half-open e-file |
| 26 | 1, gap | disagree | Nothing on the board |
| 27 | 1, finding | disagree | Favours the played future: g3 leaves f3 as a hole |
| 28 | 2, finding | disagree | Mixed: Re7 reaches the seventh in the best future, h4 hits the rook in the played one |
| 29 | 1, finding | disagree | Piece in transit: f3 counts as a hole once the knight leaves |
| 30 | 2, finding | agree | Bxf3 Qxf3 gives up the bishop pair |

- Agree by stop: gap 3 of 14, finding 5 of 16.
- Misses by reason (22):
  - Nothing on the board at the stop ply (6): rows 5, 7, 8, 13, 23, 26. Depth 1 already sees the drop at ply 1.
  - A piece in transit (6): rows 2, 3, 17, 25, 27, 29. A hole or file changes for one ply as a piece moves on or off.
  - Mid-exchange (4): rows 9, 10, 11, 18.
  - The change favours the played future, or both (6): rows 4, 15, 16, 19, 24, 28.
- Reading: both stop rules fire too early. A depth 1 eval is not a measure of what a person sees. The finding diff reacts to any piece move. The 8 agreeing reveals show what works: a structure change after a trade, a file taken, a piece hit by a pawn.

## Decision from the gate
- Gate fail. No TS port and no session player step.
- The pure function and the audit script stay, as in PR B. A second round reuses both.
- Recommended next step, one offline round on a fresh bucket with the same gate:
  1. No stop before ply 4. Show at least two moves per side.
  2. Stop only at a quiet ply: the last move is not a capture and no capture pays on the next ply.
  3. A finding counts when it holds for 2 plies in a row and the other future lacks it. Holes count only when empty in both futures.
  4. Drop the depth 1 gap. Report the depth 12 eval of both ends instead.
- If round 2 fails too, the reveal shows both lines with their engine evals and names no change. Engine facts are always true, so that needs no gate.
