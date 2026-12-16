# Plan: G6 option C, pawn weaknesses the played move creates

- Status: built 2026-12-17. Gate and sample fixed before the run. Self-reviewed. Build thread, no Cowork step.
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
