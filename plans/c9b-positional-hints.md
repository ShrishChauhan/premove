# Plan: c9 PR B, the positional hint ladder

- Status: built 2026-12-17. Gate fail: 3 of 30. Facts module and audit only. Gate and sample fixed before the run. Self-reviewed. Build thread, no Cowork step.
- Source: PR B in `plans/research-c9-lesson-structures.md`. No c8 dependency.
- Branch `feat/positional-hints` from main.
- Read first: `web/lib/session/hints.ts`, `web/lib/session/player.ts`, `web/lib/session/human-hint.ts`, `plans/g2c1-coach-probes.md`, `plans/g6c-pawn-weakness.md`, `ml/model-cards/concepts.md`.

## Why
- Today's ladder asks one generic question on quiet items: "Which of your pieces does the least?". It names no fact.
- Aagaard's three questions fit quiet positions: where are the weaknesses, which piece is worst, what does the opponent want (S3, T3).
- Each rung must show a certified fact. Without one, the rung is skipped, never invented.

## The three facts
New module `premove_chess.positional_hints`. Board facts only. The engine adds the third.
1. Weak pawns: the opponent's isolated, doubled and backward pawns, passed pawns left out. When the opponent has none, the mover's own. At most 3, by kind then square.
   - Certified: these three detectors passed the G5d precision labels (37 of 37 correct, kappa gate passed). Holes, outposts and structures are left out: their meaning gates failed (G5g, G5j, G5m).
2. Worst piece: the mover's knight, bishop, rook or queen with the fewest safe squares. Ties go to the lower piece (knight, bishop, rook, queen), then the lower square.
   - Safe square: a legal move of that piece after which the opponent's best capture sequence on it (`concepts.see`) wins no more than the move took.
3. Opponent's idea: the null-move search. The opponent's best move if the mover passed, and the mover's win-chance loss in points. Shown only at a loss of 2 points or more, the flexible-move margin of PR A. None in check.

## Quiet item (as the G6 audits define it)
- Dump positions v2, 2026-11, rapid, ply 16 on. Mistakes or worse (`MISTAKE_DROP`).
- `no_board_story(board, played)`: no ending, nothing loose, the played move drops nothing.
- The best line's first 4 plies hold no capture, check or promotion (`QUIET_PLIES`).
- One item per game.

## Offline gate (fixed before the run)
- Script: `ml/src/premove_ml/positional_hint_audit.py`. It reuses the outpost audit's loader, depth 12 and 2 engine workers. `_load` gains a pool size argument so the laptop reads 40,000 rows, not 300,000.
- Bucket 12, seed 12. Buckets 6 to 10 went to earlier rounds, so no game repeats.
- Each row holds the FEN, the best line (6 plies), the played move and each rung's text.
- Claude reads 30 rows. A rung agrees when the best move or the best line's first 4 plies use its fact:
  - Weak pawns: a move attacks, blockades or takes a named pawn, or fixes it in place.
  - Worst piece: the line moves that piece, or a move frees it (opens its line or a square).
  - Opponent's idea: the best move stops the named move or its gain.
- An item agrees when every rung it shows agrees. An item with no rung disagrees.
- Gate: 24 of 30 items agree. Per-rung rates are reported, not gated.
- Pass: wire the ladder into the session player for quiet own-game items, behind a flag off by default. Tactical items keep today's ladder (threat, key square, line). That needs a TS port of the facts and a null-move eval in win chance.
- Fail: record the result here. Ship the facts module and the audit script only.

## Steps (tests first)
1. `packages/chess-core-py/tests/test_positional_hints.py`: hand-built boards for each fact. Opponent's pawns before own, passed pawns left out, the 3 cap, a trapped bishop, a rook behind its pawns, a piece whose only squares lose it, a capture that pays, ties, no pieces. Null-move loss: a mate, a small loss under 2 points, in check.
2. `premove_chess/positional_hints.py`: `weak_pawns`, `safe_squares`, `worst_piece`, `opponent_idea`.
3. `ml/tests/test_positional_hint_audit.py`: the quiet filter and the row shape on a fake engine.
4. `ml/src/premove_ml/positional_hint_audit.py`. Run on 30 rows, then read them.
5. On a pass only: a TS port in `packages/chess-core/src/positional-hints.ts` with the same tests, and the web wiring in a follow-up PR if this one passes 400 lines.

## Done means
- `uv run pytest packages/chess-core-py/tests/test_positional_hints.py ml/tests/test_positional_hint_audit.py ml/tests/test_outpost_audit.py -q -p no:cacheprovider`: pass.
- `uv run ruff format --check`, `ruff check`, `mypy ml/src ml/tests packages/chess-core-py`: clean.
- The gate result and the 30 verdicts sit in this plan.

## Size
- Facts about 90 lines, audit about 130, tests about 160. Under 400. The web wiring would pass 400, so it goes in its own PR after a pass.

## Docs
- This plan. `docs/product/design-notes.md` and `docs/process/session-log.md`, one dated line each. `coaching-and-curriculum.md` gets the two-shapes table only on a pass.

## Self-review (docs/process/review-checklist.md)
1. Scope: PR B only. No grader, reveal or item mix. Pass.
2. Fixed decisions: the engine and detectors give the facts, no LLM decides. Pass.
3. Dependencies: none. Pass.
4. License: own code. Dump positions are CC0. Pass.
5. Security: no endpoint. Pass.
6. Tests: named above, written before the module. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. The wiring splits off. Pass.
9. No speculative code: the TS port and wiring wait for the gate. Pass.
10. Plain language: each fact is one sentence. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the run.

## Risks
- A worst piece by mobility often names an undeveloped rook. Aagaard's question means the piece that does least, so this may still help. The gate reads it.
- The 2-point idea cutoff is a first guess. Per-rung rates show whether it helps.

## Result (2026-12-17)
- Pool: 40,000 dump rows, 2,016 quiet candidates. 30 rows read with 2 engines at depth 12.
- Claude's read: 3 of 30 items agree (10%). Gate fail (24 needed).
- Per rung, agree over shown:

| Rung | Shown | Agree | Rate |
|---|---|---|---|
| Weak pawns | 24 | 3 | 13% |
| Worst piece | 30 | 15 | 50% |
| Opponent's idea | 26 | 9 | 35% |

| # | Best line start | Weak pawns | Worst piece | Opponent's idea | Item |
|---|---|---|---|---|---|
| 1 | h4 f6 f3 | skipped | no: Rh1 stays | no: O-O-O not stopped | disagree |
| 2 | ...h6 f4 Nbd7 | no: d2, f2 untouched | yes: h6 frees h7 for Bg6 | yes: h6 meets g5 | disagree |
| 3 | ...a4 Bc4 Nhf4 | no: d6 not the story | no: Bd7 stays | no: e5 not stopped | disagree |
| 4 | f4 Qg7 Qg5 | no: own a2, c2 | yes: Qh6 moves | no: Rc3 open | disagree |
| 5 | ...Bf8 e6 Nf6 | skipped | yes: Nf6 | yes: Bf8 leaves Qf7's hit | agree |
| 6 | Nc3 h5 Qa4 | skipped | yes: Nc3 frees Ra1 | no: g5 comes | disagree |
| 7 | e5 Ng4 Qd3 | no: own a3, c4 | no: Rf1 stays | no: Re8 open | disagree |
| 8 | ...g6 Re1 Bg7 | no: own a7 | yes: Bg7 | yes: castles off the e-file | disagree |
| 9 | Kh1 d5 e5 | no: own h2 | no: Bg2 stays | no: Bg4 open | disagree |
| 10 | ...h6 Nc3 d5 | skipped | no: Bg7 stays | yes: h6 meets h5 | disagree |
| 11 | ...Be7 d5 Nbd7 | yes: Be7 guards d6 | yes: Nbd7 frees Ra8 | no: Qb3 hits b7 | disagree |
| 12 | f4 a5 Ne4 | no: a6 untouched | no: Bc1 stays | no: Rd8 open | disagree |
| 13 | ...Nf4 Ng3 Rfb8 | no: own pawns | yes: Nh5 to f4 | yes: Nf4 meets Ng3 | disagree |
| 14 | Kf1 Ba4 Ne2 | no: d6 untouched | yes: Ng1 to e2 | skipped | disagree |
| 15 | ...e6 a4 Bb7 | no: h4, a3 untouched | yes: e6 frees Bf8 | no: a4 comes | disagree |
| 16 | ...Ng6 Ne2 Be6 | no: own c-pawns | no: Bd6 stays | no: e5 open | disagree |
| 17 | ...Ng4 Bb3 c6 | no: own d-pawns | no: Bf8 stays | yes: Ng4 leaves Nxf6+ | disagree |
| 18 | Ra6 Nf4 Qa3 | yes: Ra6 and Qa3 hit a7 | no: Be3 moves at ply 5 | no: Rd7 comes | disagree |
| 19 | ...h5 h3 g6 | no: d3 untouched | no: Qb8 stays | skipped | disagree |
| 20 | ...Nf6 g4 Bg6 | skipped | yes: Nf6 frees Rh8 | no: a3 comes | disagree |
| 21 | Kd5 h5 Kc6 | yes: Kc6 hits b5, b6 | yes: Kc6 rescues Na8 | skipped | agree |
| 22 | Ne6 Rd6 Rde1 | no: d5, a6 untouched | yes: Ne6 | yes: Ne6 blocks the e-file | disagree |
| 23 | ...f5 Nf3 Bf6 | no: a4 untouched | no: Bd8 stays | no: h6 comes | disagree |
| 24 | Raf2 Re7 Be5 | no: d5 untouched | no: Bb1 stays | no: Rc4 open | disagree |
| 25 | ...Kf8 Qf4 Kg7 | no: own d5 | no: Ra8 stays | skipped | disagree |
| 26 | Nh4 O-O Qh5 | no: own e-pawns | no: Bb3 stays | no: Ng6 open | disagree |
| 27 | ...Nd8 g3 Nf7 | no: Ng5 hits e4 at ply 5 | yes: Nc6 to d8 | no: g3 comes | disagree |
| 28 | Ba4 Nd4 Rd1 | no: own e4 | no: Bh6 stays | no: Bd7 open | disagree |
| 29 | d4 Ng4 Be3 | no: e6 untouched | yes: d4 frees Bc1 | yes: Be3 covers f2 | disagree |
| 30 | c3 Bb6 a4 | skipped | yes: a4 gives Ra1 room | yes: c3 covers d4 | agree |

- Weak pawns almost never drive the best move in a quiet own-game mistake. Half the named pawns are the mover's own. This matches G6c (8 of 30).
- The worst piece is the strongest rung. It often names a piece the best line develops or frees.
- A 2-point null-move cutoff fires on 26 of 30 items. Most named replies are ordinary moves the best move ignores.
- Decision from the gate: no TS port, no web wiring, no flag. Tactical and quiet items keep today's ladder. `positional_hints` stays for offline audits.

## Options after the fail (for Shrish)
- A (recommended): stop here. Today's quiet rung ("Which of your pieces does the least?") already asks Aagaard's worst-piece question without naming a piece. The facts stay offline.
- B: a worst-piece round with a tighter rule: 0 or 1 safe squares. Dev read on these rows, not a test: 11 of 22 agree. A pass is unlikely.
- C: an idea rung with a 10-point cutoff. Dev read on these rows: 5 of 15 agree. A pass is unlikely.
- The research plan's other PRs do not depend on this one. PR A (graded scoring) is the next c9 step.
