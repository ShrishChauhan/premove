# Plan: c9 PR C, the two-futures reveal

- Status: round 2 built 2026-12-17. Gate fail: 14 of 30 (round 1: 8 of 30). Function and audit only. Gate and sample fixed before the run. Self-reviewed. Build thread, no Cowork step.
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

## Round 2 (fixed before the run, 2026-12-17)
- Branch `feat/two-futures-r2` from main. Same function and audit, changed stop rules.
- Rules:
  1. No stop before ply 4.
  2. Stop only on a quiet ply in both futures. The last move is not a capture, and no capture on the next ply pays.
  3. A finding counts when it holds 2 plies in a row in one future and the other future lacks it. A hole counts only when its square is empty in both futures.
  4. No depth 1 gap. Each ply gets a depth 12 win chance. The reveal reports both ends and never stops on them. Max 6 plies still.
- A pending capture pays when the side to move gains material after SEE (`relations.win`).
- Tests first: no stop before ply 4, a one-ply finding does not stop, a capture blocks the stop, a pending capture blocks the stop, a hole under a piece does not count, a win chance gap does not stop.
- Fresh sample: bucket 15, seed 15. Buckets 6 to 14 and 20 went to earlier rounds.
- Read and gate unchanged: the same agree definition, 24 of 30.
- Pass: plan the TS port and the session player reveal step as the next PR. Do not build it.
- Fail: record miss reasons. Recommend the fallback as the next PR: both lines with engine evals, no named change.

## Round 2 result (2026-12-17)
- Sample: dump positions v2, 2026-11, rapid, bucket 15, seed 15, 400 games per band. 73 of 400 games had a slide at 1200, 100 of 400 at 1600. 15 slides per band.
- Rows live in `ml/data/two-futures-v2` (gitignored). 2 engines, about 20 minutes.
- Stops: 13 at a finding (9 at ply 4, 3 at ply 5, 1 at ply 6), 17 ran to the end. None before ply 4.
- Claude read each reveal on the board with the round 1 agree definition.

| Gate | Result | Target | Verdict |
|---|---|---|---|
| Visible change that favours the best future | 14 of 30 | 24 of 30 | fail |

| Row | Stop | Read | Reason |
|---|---|---|---|
| 1 | 6, end | disagree | Nothing on the board |
| 2 | 4, finding | agree | cxd5 and Nxd5 win a pawn |
| 3 | 4, finding | agree | Qxd4 wins a pawn and keeps the bishop pair |
| 4 | 6, end | agree | c4-c5 loses the c-pawn |
| 5 | 6, end | disagree | Nothing on the board |
| 6 | 6, end | disagree | Nothing on the board |
| 7 | 6, end | agree | dxe5 and fxe3 leave White doubled, isolated e-pawns |
| 8 | 6, end | disagree | Trivial: open files after a queen trade |
| 9 | 6, end | disagree | Mid-exchange: fxe4 is pending |
| 10 | 5, finding | disagree | Trivial: the h-pawn moved, still isolated and passed |
| 11 | 6, end | agree | Rd1 wins the d4 pawn back |
| 12 | 6, end | disagree | Mid-exchange: d4 forks queen and bishop |
| 13 | 6, end | disagree | Mid-exchange: Nxe5 is pending |
| 14 | 6, end | agree | Rc8 wins the c5 pawn |
| 15 | 4, finding | disagree | Favours the played future: the a7 rook on the seventh |
| 16 | 4, finding | disagree | Mixed: e5 hits the f6 knight, Rc1 takes the c-file |
| 17 | 6, end | agree | Qxc7 lets the rook take b7 and a5 |
| 18 | 5, finding | agree | Rc8 takes the half-open c-file |
| 19 | 6, end | agree | g5 wins the e5 pawn and keeps the c3 passer |
| 20 | 4, finding | agree | e5 leaves d6 backward and d5 a hole |
| 21 | 5, finding | agree | f4 gives Black the e4 outpost and leaves e3 backward |
| 22 | 4, finding | disagree | Mixed: Bxc6+ gives the bishop pair but breaks Black's pawns |
| 23 | 4, finding | disagree | Trivial: the a-pawn and rooks moved |
| 24 | 6, end | disagree | The listed hanging knight is pinned against the queen |
| 25 | 6, end | agree | e4 hits the f3 knight |
| 26 | 4, finding | disagree | Trivial: rook moves, and a hole that favours the played future |
| 27 | 6, end | agree | Qe5 hits the loose g5 bishop |
| 28 | 4, finding | disagree | Trivial: file findings change after a queen trade |
| 29 | 6, finding | disagree | Mixed: Black's rook on the seventh, White's passed c-pawn |
| 30 | 6, end | agree | c4 doubles Black's d-pawns. d4 lets Black win the e4 pawn |

- Agree by stop: finding 5 of 13, end 9 of 17.
- Misses by reason (16):
  - Nothing on the board (3): rows 1, 5, 6.
  - A trivial finding: a piece or pawn moved, or a queen trade changed a file (5): rows 8, 10, 23, 26, 28.
  - Mid-exchange or a pending tactic (4): rows 9, 12, 13, 24.
  - Mixed, or favours the played future (4): rows 15, 16, 22, 29.
- Reading: the stop rules work as meant. No stop came before ply 4 or on a capture. But a lasting finding still marks a change a person would see in only 5 of 13 stops. Most agreeing rows show material or a threat, which the engine lines carry on their own.

## Decision from round 2
- Gate fail. No TS port of `reveal` and no named change in the session player.
- `reveal` and the audit stay as research code. No third round: two rounds missed the gate by a wide margin.
- Next PR, the fallback: both lines with engine evals, no named change. Engine facts need no gate.
  - `packages/chess-core`: a pure function that builds the two lines from engine output. The best line is MultiPV 2 when the played move is best. 6 plies each.
  - Session player: a reveal step after a slide item. The start board, then each line move by move with its win chance at the end.
  - Text names no concept. It says the engine's line keeps more win chance, with both numbers.
  - The engine runs in the browser at depth 12, as the session player does now. Behind a build flag, off.
  - Tests first for the line builder. About 300 lines.

## Round 2 self-review (docs/process/review-checklist.md)
1. Scope: round 2 of PR C only. No UI, no TS port. Pass.
2. Fixed decisions: the engine gives lines and evals, detectors give findings. No LLM decides. Pass.
3. Dependencies: none. Pass.
4. License: own code. Dump positions are CC0. Pass.
5. Security: no endpoint. Pass.
6. Tests: the six rule tests named above came first. Pass.
7. Done means: the round 1 commands, rerun. Pass.
8. Size: about 300 changed lines. Pass.
9. No speculative code: the fallback PR is planned, not built. Pass.
10. Plain language: each rule is one sentence. Pass.
11. Docs: this plan, the c9 research plan, design notes and the session log. Pass.
