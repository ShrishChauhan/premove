# Plan: G6 option C, pawn weaknesses the played move creates

- Status: built 2026-12-17. Gate fail: 8 of 30. Module and audit only. Gate and sample fixed before the run. Self-reviewed. Build thread, no Cowork step.
- Row: G6 in `plans/phase-g-h-rows.md`. Deps: G5 (done), G6 part 1 (PR 238).
- Branch `feat/g6-pawn-weakness` from main. PR 240 (`feat/g6-outpost-round3`) may still be open. This PR does not touch its files: `concept_contrast.py`, `outpost_audit.py`, `plans/g6-concept-relevance.md`.
- Read first: `plans/g6-concept-relevance.md` on PR 240's branch, `plans/g5c-pawn-structures.md`, `plans/g5e-concept-rule-tightening.md`, `premove_chess.concepts` pawn detectors.

## Why this rule
- Three outpost rounds read 13, 18 and 17 of 30. Each miss kind needed a move-by-move reading.
- An outpost is a gain the best move offers. A pawn weakness is a cost the played move pays. The cost stays on the board, so a board check can see it after the reply line.
- Pawn rules had no not-meaningful labels in G5d. Round 3 rows 2 and 23 were king-pawn stories already.

## Contrast rule
`created_weakness(fen, best_line, played_uci, reply_line)` in the new module `premove_chess.pawn_contrast`. It returns the weakness or None.
1. The best move is not the played move.
2. The played move leaves the mover a new isolated, doubled or backward pawn (`concepts.isolated_pawns`, `doubled_pawns`, `backward_pawns`). New means the same kind on the same square was not there before. Passed pawns do not count.
3. The best line's first 4 plies leave the mover no new weakness.
4. The weakness still stands after the reply line's first 4 plies.
5. Tactic filters from the outpost rounds:
   - The first 4 plies of the best line hold no capture, check or promotion.
   - The first 4 plies of the reply line hold no capture, check or promotion. The first reply may take back on the played move's square, so a pawn trade passes.
   - No piece or pawn of the mover can be taken for a gain by SEE before the move.
   - After the played move, the other side's best SEE gain is no more than what the played move took. This replaces the v2 check, which dropped every pawn trade.
   - No ending: `few_pieces(board, either=True)` is false.
- The caller adds the eval loss: mistake or worse (`MISTAKE_DROP`).
- No new dependency. The module imports only `concepts`.

## Audit (gate fixed before the run)
- Script: `ml/src/premove_ml/pawn_audit.py`. It reuses the outpost audit's sample loader, depth and engine count.
- Source: dump positions v2, 2026-11, rapid, ply 16 on, pool of 300,000 rows. Bucket 10, seed 10. Rounds 1 to 3 used buckets 6 to 9, so no game repeats.
- Candidates: mistakes or worse where the played move creates a weakness and no board story stands out. One per game.
- Engine: the product build in Node, depth 12, MultiPV 1, a new game per search, 2 engines. The main checkout's `node_modules` stays read-only.
- Keep the first 30 rows where the rule fires. Rows go to `ml/data/pawn-audit-v1` (gitignored).
- Read: Claude reads each row on the board, with the best line, the played move, the drop and the reply line.
- Agree: the weakness is true and is a real part of why the played move is worse. The reply line or the best line shows the weak pawn matters: it gets attacked, blockaded, or it costs a square.
- Disagree: a bigger story. The played move walks into a tactic, weakens the king, loses time in an attack, or the weak pawn plays no part.
- Gate: 24 of 30 agree (80%).
- Pass: plan the wiring as a follow-up part. Fail: record the misses and recommend a next step.

## Build
1. Tests first: `packages/chess-core-py/tests/test_pawn_contrast.py`. Hand-built boards: a push that leaves a backward pawn, a trade that isolates a pawn, doubled pawns, passed pawns left out, the same move, a best line that weakens later, a capture or check in either line, the recapture exception, a weakness the reply line mends, an ending, a loose piece, a dropped guard, illegal moves.
2. `packages/chess-core-py/src/premove_chess/pawn_contrast.py`: the rule above.
3. `ml/src/premove_ml/pawn_audit.py` with a `--limit`. Its sampling helpers get `ml/tests/test_pawn_audit.py`.
4. The audit run and the read, recorded below.

## Files
- New: this plan, `pawn_contrast.py` and its test, `pawn_audit.py` and its test.
- Docs: `plans/phase-g-h-rows.md` (G6 row only), `ml/model-cards/concepts.md` (new section), `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run ruff format --check` and `uv run ruff check`: clean.
- `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- `uv run pytest packages/chess-core-py/tests/test_pawn_contrast.py ml/tests/test_pawn_audit.py -q -p no:cacheprovider`: pass.
- The audit: 30 rows, 2 engines.

## Size
About 150 lines of rule code, 110 of audit script, 160 of tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: G6 option C, module and audit only. No wiring in this PR. Pass.
2. Fixed decisions: the engine picks the moves, the detectors name the weakness, no LLM decides. Pass.
3. Dependencies: none. Pass.
4. License: no engine or Lichess code copied. Dump positions are CC0. Pass.
5. Security: no endpoint. Pass.
6. Tests: written before the rule. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines of code. Pass.
9. No speculative code: the move tag, card and coach fact wait for the gate. Pass.
10. Plain language: each rule is one sentence. Pass.
11. Docs: named above. Pass.

## Result (2026-12-17)
- Bucket 10, seed 10: 1,152 candidates, 30 rows. About 3 minutes with 2 engines. Rows live in `ml/data/pawn-audit-v1` (gitignored).
- Claude's read: 8 of 30 agree (27%). Gate fail (24 needed).

| Row | Weakness | Read | Reason |
|---|---|---|---|
| 1 | backward d6 | disagree | c5 shuts in the b6 bishop and the a5 knight. d6 plays no part |
| 2 | backward a3 | disagree | a3 loses time and Re2 invades. Both a-pawns are fixed |
| 3 | backward f2 | disagree | g4 takes the queen's flight square. Re5 and Rh5 trap it |
| 4 | isolated c5 | agree | dxc5 wins a pawn but doubles and isolates the c-pawns. Be3 hits c5 |
| 5 | backward d5 | agree | Bd4 blockades in front of d5 and Nf4 hits it |
| 6 | backward d6 | disagree | c5 hands White the b4 lever with the king in the centre. d6 was fixed already |
| 7 | backward e3 | agree | f4 leaves e3 behind and g3 open. Rg3 hits e3 |
| 8 | isolated a5 | disagree | The a-pawn was isolated on a6 already. Nf4 and the king attack decide |
| 9 | backward c2 | disagree | An attack on the c1 king with a5-a4 and Nb4. The drop is too big for structure |
| 10 | backward g4 | disagree | h3 closes the h-file and ends Black's attack. Nothing hits g4 |
| 11 | backward c6 | disagree | a4 hits b5 and opens the a-file. c6 sits behind White's own c5 pawn |
| 12 | isolated g4 | disagree | The g-pawn was isolated on g5 already. Queen checks decide |
| 13 | backward d6 | agree | c5 gives up d5. Nd5 lands in front of d6 and hits f6 |
| 14 | doubled d5 | disagree | Bf6 and the h6 pawn hold the Black king. The d-pawns play no part |
| 15 | backward d6 | agree | c5 takes away c7's guard of d6. Nf5 hits d6 |
| 16 | isolated h5 | disagree | The h-pawn was isolated on h6 already. The rook ending turns on activity |
| 17 | backward b3 | disagree | The rule names b3. d3 is the pawn that falls to Nf4xd3 |
| 18 | isolated h5 | disagree | The h-pawns were isolated and doubled already. The f6 break is the point |
| 19 | backward d6 | agree | c5 gives up d5. Nd5 lands with a tempo on the queen |
| 20 | backward d6 | agree | c5 gives the queen d5, where it hits d6 and the b7 rook |
| 21 | isolated a5 | disagree | The a-pawn was isolated on a6 already. The passed b-pawn decides |
| 22 | isolated b2 | disagree | Nxb4 and Bd3 win the exchange on f1. A tactic after the trade |
| 23 | backward a6 | disagree | c5 frees Black and Rd7 invades. a6 plays no part |
| 24 | doubled c6 | disagree | The c-pawns were doubled already. Knight play decides |
| 25 | backward c4 | disagree | Qb6, Rb8 and Bc3 take the queenside. Nothing hits c4 |
| 26 | backward f6 | disagree | g5 drops h5's guard and Ng3 hits h5. f6 plays no part |
| 27 | backward b3 | disagree | a4 gives up the b4 lever. Black's f5 plan is the story |
| 28 | isolated a4 | disagree | The a-pawn was isolated on a5 already. Piece play on the e-file decides |
| 29 | isolated d4 | agree | exf6 gives up the e5 wedge. d4 stands alone against Qb6 and Nc6 |
| 30 | backward h5 | disagree | The Black king in the centre and Rb3 on the queen decide. Nh4 comes in both lines |

- Misses by story:
  - The pawn was weak before it moved (7): rows 8, 12, 16, 18, 21, 24, 28. A rule flaw: "new" keys on the square, so a weak pawn that steps forward counts as new.
  - Levers and closed files (4): rows 6, 10, 11, 27. The move gives or gives up a pawn break. The named pawn plays no part.
  - Tactics and trapped pieces (3): rows 1, 3, 22.
  - King safety (3): rows 9, 14, 30.
  - Piece activity and invasion (3): rows 2, 23, 25.
  - The wrong pawn named (2): rows 17, 26.
- Dev-set check, not a test: drop the moved weak pawns and keep rows where an enemy piece lands on the weak pawn's stop square or hits the pawn in the reply line's first 6 plies. 10 rows stay and 7 agree (70%). That is under the gate on the rows it was fit to.
- Decision from the gate: no move tag, card or coach fact. `pawn_contrast` stays for offline audits.

## Decisions for Shrish (after the build)
- Four rounds over two concepts read 13, 18, 17 and 8 of 30. The misses are tactics, levers, king safety and activity. A detector diff cannot tell them apart.
- A (recommended): stop board contrast rules for G6. Rewrite the G6 Done check: concept cards stay locked to tactics and tags, and concepts stay board facts. Move on to G8.
- B: a round 2 with the moved-pawn fix and the reply-line use check on bucket 11. The dev set reads 70%, so a pass is unlikely. About an hour.
- C: ground the contrast in the engine's own eval terms (H5 traces: the pawn-structure term of the best line against the played line). Needs a new plan and a Kaggle run for the GPL binary.
