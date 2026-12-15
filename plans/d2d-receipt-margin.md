# D2d: a Not yet receipt needs more than a pawn at stake

Design queue row D2d, after Shrish's check of the D2c sample (`plans/d2c-receipt-fix.md`). Branch `feat/receipt-margin`.

## Shrish's D2c sample (2026-12-15)

Shrish answered 9 of 10 items and agreed on 8. That is 89%, under the 90% bar. Both items he did not agree on are the two receipts Claude had marked unsure:

- `xZ9EPKTC-14`, Not yet: he marked it incorrect. After c5 the opponent's best move is Ne5. It does not go for the knight.
- `ByTpKur4-24`, Not yet: left blank.

In both, taking the named knight wins only one pawn after the exchange. His other notes:

- `ft9IRNKT-24` and `YIj1hH7e-28`, Held: the receipt could also say the move captured a free piece.
- `jVSwE2P7-12`, Not yet: a receipt could explain why a capture was not free, because of the recapture. Not in this row.
- `nmpaSWvA-48`, Not yet: he felt the move was a blunder, not a mistake. The receipt shows no grade, so no change.

## Goal

A Not yet receipt names a piece only when taking it wins more than a pawn. Pawn-margin cases give no receipt.

## Rules

`premove.focus.receipt.moment` changes. Held keeps its D2c rule.

1. Not yet reads only loose pieces whose `relations.hanging` gain is 2 pawns or more. The constant is `MIN_GAIN = 2`.
2. The rest of the Not yet rule stays: the grade is an inaccuracy or worse, and the best gain is more than the move took.
3. Held: when the move captured a piece and the other side wins nothing by taking back on that square, the text says so. It reads "You played Qxd6, took a free bishop and left no piece loose."

### Why 2 pawns, not 3

The brief named "more than a pawn" and also 3 points. The two conflict on the tests. At 3, three right D2a Not yet receipts (b4, c6, g5, each a 2-pawn gain) drop out. So do 9 D2c Not yet receipts labeled right, among them `jVSwE2P7-12`, which Shrish agreed with. At 2, only the two 1-pawn receipts drop. The threshold is fixed here, before the rerun, and is not tuned after.

## Tests (first)

In `api/tests/test_focus_receipt.py`, pure:

- `xZ9EPKTC-14` (c5) and `ByTpKur4-24` (Ne5), as FEN and move, give no moment.
- A threatened knight that takes a free knight is Held, and the text names the free knight.
- The D2a table and every other existing test keep their results.

In `ml/tests/test_receipt_audit.py`: `--exclude` reads several labels files. `played_games` returns the games of all of them.

## Audit (D2a method, new games)

- `--exclude` may be given more than once.
- Build with seed 3 from shard 0 of the 2026-11 dump. Exclude the D2a and D2c games. Keep 25 Held and 25 Not yet, one per game and player.
- Claude labels each receipt on the board, with the D2a label rules. Gate: 2 or fewer wrong.
- Output goes to `ml/data/receipt-audit-v3/` in the worktree. Then copy `labels.csv`, `summary.json` and the 10-item `audit/` folder to `ml/data/receipt-audit-v3/` in the main checkout.

## Files

- `api/src/premove/focus/receipt.py`: the margin and the free capture. About 15 changed lines.
- `api/src/premove/focus/templates.py`: the Held clause. About 3 lines.
- `api/tests/test_focus_receipt.py`: the tests above. About 30 lines.
- `ml/src/premove_ml/receipt_audit.py`: `--exclude` repeats, `played_games`. About 10 lines.
- `ml/tests/test_receipt_audit.py`: one test. About 12 lines.

## Dependencies

None.

## Size

About 70 code lines with tests.

## Checks

- `uv run ruff format --check api ml`, `uv run ruff check api ml`, `uv run mypy api/src` pass.
- `uv run mypy ml/src ml/tests packages/chess-core-py` passes.
- `uv run pytest -q --tb=short -p no:cacheprovider --basetemp <worktree>/.pytest-tmp api/tests/test_focus_receipt.py -k "not receipt_needs and not no_completed and not reads_own"` passes. Database tests run in CI.
- `uv run pytest -q --tb=short -p no:cacheprovider --basetemp <worktree>/.pytest-tmp ml/tests/test_receipt_audit.py` passes.
- The v3 `summary.json` shows 2 or fewer wrong.

## Docs

- This plan: the result section.
- `plans/design-queue.md`: a D2d row, taken, then built.
- `docs/product/design-notes.md`: one dated line.
- `docs/process/session-log.md`: one dated line.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only the margin, the optional Held clause and the audit rerun.
2. Fixed decisions: pass. Board code decides every claim. No LLM text.
3. Dependencies: pass. None.
4. License: pass. No GPL code. SEE comes from our own `relations` module.
5. Security: pass. No route change, no secrets. Audit output stays in gitignored data folders.
6. Tests: pass. Named above, written before the fix.
7. Done means: pass. Each check has a command. The gate is a count from `labels.csv`.
8. Size: pass. About 70 code lines.
9. No speculative code: pass. One constant and one clause. The recapture note waits.
10. Plain language: pass. The threshold choice is explained above.
11. Docs: pass. Listed above.

## Result (2026-12-15)

Gate pass: 0 wrong of 50. 25 Held and 25 Not yet, all right on the board.

- Source: 1,500 games of shard 0 of the 2026-11 dump, seed 3. D2a and D2c games left out. 2,840 receipts, 25 per kind kept.
- The two D2c borderline receipts now give no receipt. Every D2a and D2c test keeps its result.
- 7 of 25 Held receipts name a free capture. In 2 of them the captured pawn was defended, but the exchange on that square wins nothing back. SEE calls that free.
- Three Not yet labels are unsure: `MNgzuRNK-26`, `MzGKpJQK-24` and `x2WlucH6-22`. Each named piece can be taken and lost by SEE. Each move also makes a counter threat, like D2a `R8EvsE4Q-33`.
- Claude labels: `ml/data/receipt-audit-v3/labels.csv`. Counts: `summary.json`.
- Shrish's sample: 10 items, 5 per kind, in `ml/data/receipt-audit-v3/audit`. Two of the unsure items are in it. No sampled Held item has a free capture. Serve it with `uv run --package premove-ml python -m premove_ml.audit_ui --dir ml/data/receipt-audit-v3/audit`.
