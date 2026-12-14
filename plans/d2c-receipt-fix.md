# D2c: fix the game receipt rules, then audit again

Design queue row D2c, after the D2a audit failed (`plans/d2a-receipt-audit.md`). Branch `feat/receipt-fix`.

## Goal

Make every Not yet receipt true on the board. D2a found 14 wrong of 50: 10 trades, 2 pins and 2 checks. All 25 Held receipts were right.

## Rules

`premove.focus.receipt.moment` changes. `hanging_pieces` from `board_tags` leaves it.

1. Loose means the other side has a legal capture of the piece that wins material by SEE. `premove_chess.relations.hanging` already does this. It reads legal moves only, so a pinned attacker cannot take. After a check the other side must answer it first, so a capture that leaves the check stands is not legal.
2. Before the move, `relations.threatened` lists the owner's loose pieces. In check, a piece counts only when every legal reply still loses it. D2a Held receipt `6VPrVmMn-37` drops out: Rxe1 answered the check and saved the rook in one move. A first try passed the check instead. It named a pinned, defended knight as loose in a new game, so it was dropped.
3. A Not yet move must lose more than it took. Taken: the captured piece plus any promotion gain. Lost: the largest `relations.hanging` gain after the move. A capture with an equal recapture is a trade, not a miss. A winning capture is not a miss either.
4. The named piece stays the most valuable loose piece. Ties go to the first square name.
5. Held stays: a piece was loose before, none is loose after, and the grade is good.

## Tests (first)

In `api/tests/test_focus_receipt.py`, pure:

- A knight that takes a knight and is taken back in a mistake is not counted.
- A rook that takes a defended queen in a blunder is not counted.
- A bishop that moves onto a pinned knight's attack is not counted.
- A bishop that gives a discovered check onto a knight's attack is not counted.
- In check, a pinned knight that is only a trade after the reply is not counted.
- The 50 D2a positions, as FEN and move. The 14 wrong ones give no moment. 24 Held ones stay Held on the same square. `6VPrVmMn-37` gives no moment, as rule 2 says. The 11 right Not yet ones stay Not yet on the same square.

The existing moment, receipt and text tests must still pass.

## Audit (D2a method, new games)

- `ml/src/premove_ml/receipt_audit.py` gains `--exclude`, a labels file whose games are skipped. Output goes to `ml/data/receipt-audit-v2/`.
- Build with seed 2 from shard 0 of the 2026-11 dump, excluding the D2a games. Keep 25 Held and 25 Not yet, one per game and player.
- Claude labels each receipt on the board, with the D2a label rules. Gate: 2 or fewer wrong.
- If it passes, write Shrish's 10-item sample, 5 per kind, labels hidden, to `ml/data/receipt-audit-v2/audit` in the main checkout. `write_audit` draws half the sample per kind, because the shared sampler does not balance kinds.

## Files

- `api/src/premove/focus/receipt.py`: the rules above. About 30 changed lines.
- `api/tests/test_focus_receipt.py`: the tests above. About 90 lines, most of them the 50-position table.
- `ml/src/premove_ml/receipt_audit.py`: `--exclude` and a sample drawn per kind. About 20 lines.
- `ml/tests/test_receipt_audit.py`: one test for the exclusion. About 15 lines.

## Dependencies

None.

## Size

About 150 code lines with tests.

## Checks

- `uv run ruff format --check api ml`, `uv run ruff check api ml`, `uv run mypy api/src` pass.
- `uv run mypy ml/src ml/tests packages/chess-core-py` passes.
- `uv run pytest -q --tb=short -p no:cacheprovider --basetemp <worktree>/.pytest-tmp api/tests/test_focus_receipt.py -k "not receipt_needs and not no_completed and not reads_own"` passes. Database tests run in CI.
- `uv run pytest -q --tb=short -p no:cacheprovider --basetemp <worktree>/.pytest-tmp ml/tests/test_receipt_audit.py` passes.
- The v2 `summary.json` shows 2 or fewer wrong.

## Docs

- This plan: the result section.
- `plans/design-queue.md`: a D2c row, taken, then built.
- `docs/product/design-notes.md`: one dated line.
- `docs/process/session-log.md`: one dated line.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only the `moment` fix and the audit rerun. D9 stays out.
2. Fixed decisions: pass. Board code decides every claim. No LLM text.
3. Dependencies: pass. None.
4. License: pass. No GPL code. SEE comes from our own `relations` module.
5. Security: pass. No route change, no secrets. Audit output stays in gitignored data folders.
6. Tests: pass. Named above, written before the fix.
7. Done means: pass. Each check has a command. The gate is a count from `labels.csv`.
8. Size: pass. About 150 code lines.
9. No speculative code: pass. Reuses `relations.hanging`. No new detector.
10. Plain language: pass. No open decision for Shrish.
11. Docs: pass. Listed above.

## Result (2026-12-15)

Gate pass: 0 wrong of 50. 25 Held and 25 Not yet, all right on the board.

- Source: 1,500 games of shard 0 of the 2026-11 dump, seed 2. D2a games left out. 2,883 receipts, 25 per kind kept.
- No failure kind remains. Trades, pins and checks no longer give a Not yet receipt.
- Two labels are unsure: `ByTpKur4-24` and `xZ9EPKTC-14`. The capture of the named knight wins only a pawn after the exchange. It fits "wins material", but the piece is close to a trade.
- Claude labels: `ml/data/receipt-audit-v2/labels.csv` in the worktree that built it. Counts: `summary.json`.
- Shrish's sample: 10 items, 5 per kind, in `ml/data/receipt-audit-v2/audit`. Serve it with `uv run --package premove-ml python -m premove_ml.audit_ui --dir ml/data/receipt-audit-v2/audit`.
