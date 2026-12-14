# D2a: the 50-receipt audit for the game receipt

Design queue row D2, follow-up D2a (`plans/d2-focus-receipt.md`, section "D2a audit"). Branch `feat/receipt-audit`. The receipt label is Held or Not yet since D2b (`plans/d2b-d16-d4b-motivation.md`). The stored outcome stays `missed`.

## Goal

Check that receipts tell the truth on the board. Gate: 2 or fewer wrong of 50.

## Source and grades

- Moves come from the Lichess dump month `ml/data/dumps/positions-v2/2026-11`, one shard. DuckDB reads it with a 512 MB limit and 2 threads. No data file is opened directly.
- The dump carries Lichess evals on every move. `premove_chess.error_class` grades each move from them, as the product does for imports. No engine run is needed.
- A move without an eval before or after is skipped.

## Receipts

- `premove.focus.receipt.build_receipt` runs on one side's moves of one game. Its `shown` moment is the receipt. `premove.focus.templates.receipt_text` writes the sentence. Same code as `GET /focus/receipt`.
- Take 25 Held and 25 Not yet receipts. One per game and one per player.
- Game order comes from a seeded hash, so a rerun picks the same games.

## Labels

Claude labels each receipt by reading the board before and after the move. One wrong fact makes the receipt wrong.

1. Move number and SAN match the game.
2. The named piece stands on the named square: before the move for Held, after it for Not yet.
3. The piece is really loose: the other side can capture it legally and win material.
4. Held: the move left no piece of the mover loose. Not yet: the outcome fits the grade.
5. The sentence is true as a whole.

A failure gets a kind, such as `pin` or `trade`. Labels go to `labels.csv` in the round folder.

## Shrish's sample

- `label_rounds.sample` draws 10 of the 50, 5 per kind, with seed 1.
- The `audit_ui` folder holds `audit-claims.csv` with two boards: before the move with the move arrow, and after it. Claude's labels go to `audit-hidden.json`. The page shows one only after Shrish answers.
- Serve: `uv run --package premove-ml python -m premove_ml.audit_ui --dir ml/data/receipt-audit-v1/audit`.

## Files

- `ml/src/premove_ml/receipt_audit.py`: build, sample and count. About 220 lines.
- `ml/tests/test_receipt_audit.py`: grade from dump evals, one receipt per game and player, sample folder with hidden labels. About 90 lines.
- `api/src/premove/py.typed`: an empty marker, so mypy on `ml/src` reads the `premove` types.
- Output, gitignored: `ml/data/receipt-audit-v1/` with `labels.csv`, `summary.json` and `audit/`.

## Dependencies

None. `premove-ml` imports `premove.focus` from the workspace. The root dev group already installs `premove-api`, so CI's `uv sync --locked` has it.

## Size

About 320 lines with tests. The builder is about 220 of them.

## Checks

- `uv run ruff format --check ml`, `uv run ruff check ml` pass.
- `uv run mypy ml/src ml/tests packages/chess-core-py` passes.
- `uv run pytest ml/tests/test_receipt_audit.py -q --tb=short -p no:cacheprovider --basetemp <worktree>/.pytest-tmp` passes.

## Docs

- This plan: the result section.
- `docs/product/design-notes.md`: one dated line.
- `docs/process/session-log.md`: one line.
- `plans/design-queue.md`: the D2 row result.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D2a. A fix to `moment` is a follow-up row if the gate fails.
2. Fixed decisions: pass. The engine grade and the board decide every claim. No LLM text.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. No route, no secrets. Output stays in the gitignored data folder.
6. Tests: pass. Named above, written before the builder.
7. Done means: pass. Each check has a command. The gate is a count from `labels.csv`.
8. Size: pass. About 320 lines.
9. No speculative code: pass. One builder for this round.
10. Plain language: pass.
11. Docs: pass. Listed above.

## Result (2026-12-15)

Gate fail: 14 wrong of 50. All 25 Held receipts are right. 14 of 25 Not yet receipts are wrong.

| Failure | Count | What happened |
| --- | --- | --- |
| trade | 10 | The move captured a piece of equal or higher value. The recapture only completes the trade, so no piece was lost to a loose square. |
| pin | 2 | The only attacker is pinned to its king. It cannot take the piece. |
| check | 2 | The move gives check. The other side must answer it and cannot take the piece. |

- Source: 800 seeded games from shard 0 of the 2026-11 dump. 1,540 receipts, 25 Held and 25 Not yet kept.
- Claude labels: `ml/data/receipt-audit-v1/labels.csv`. Counts: `summary.json`.
- Shrish's sample: 10 items, 5 per kind, in `ml/data/receipt-audit-v1/audit`. Serve it with `uv run --package premove-ml python -m premove_ml.audit_ui --dir ml/data/receipt-audit-v1/audit`.
- One doubt: in Not yet receipt `R8EvsE4Q-33` the loose knight can be taken, but the move also attacks the queen. Labeled correct, marked unsure.
- Decision for Shrish: Claude counts an even trade as a wrong Not yet. Without that rule, 4 of 50 are wrong and the gate still fails. Recommendation: keep the rule. A receipt that blames a trade teaches the wrong lesson.

## Fix for `moment` (next row, before D9)

- Count a piece as loose only when the other side has a legal capture. This drops pins and checks.
- A Not yet move must lose more than it captured. A capture followed by an equal recapture is a trade, not a miss.
- Rerun this audit on new seeds after the fix.
