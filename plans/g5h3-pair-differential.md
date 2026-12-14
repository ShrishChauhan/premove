# Plan: G5h round 3, pair differential

- Status: built 2026-12-14. Self-reviewed, build thread, no Cowork step.
- Source: `plans/research-c3-pair-differential.md` (cycle 3, updated in cycle 4). Branch `feat/pair-differential`.
- Problem: G5h rounds 1 and 2 fail at 24 of 30 clear. Board A holds a bigger story, or reach misses castling and moving blockers on board B. Shrish matched Claude on 10 of 18.

## Build
1. Tests first in `ml/tests/test_contrast_pairs.py`: pawn endings, the one-story check, castling reach, blocker reach, and B grades that the wider reach removes.
2. `pawn_ending(board)`: no pieces besides kings and pawns. Such a board leaves the pool.
3. `one_story(board, lines)`: the board fails when the best move beats the second by 100 cp or more, or the best move is a check or takes a piece worth 3 or more. One legal move also fails.
4. Engine run: the product engine build at depth 12, MultiPV 2, 2 engines, on the quiet boards left after step 2. Lines are cached in `stories.json` in the output folder.
5. `wide_reach(board, kind, text)`: plain reach, or 1 plus plain reach after one first move. A first move is a legal castling move or a move of an own piece that stands in a reaching piece's line. Capped at 3.
6. Board B only: a B grade that rests on "no piece gets there" becomes no grade when `wide_reach` finds a route. Grade A does not change.
7. Defaults: output `ml/data/contrast-pairs-v3`, seed 2. The pair rule, grades, quiet filter and seed handling stay.
8. The summary reports drops per check, the gap distribution, kinds and the gate.
9. Board reading with the timeout step: Claude first writes the biggest story on each board, then reads the concept. A pair is unclear when board A's biggest story is not the concept. Shrish's notes count: a reach that lands in a losing trade, or a fast knight route the rule missed, makes a pair unclear.
10. Gate pass: a label-round sample audit for Shrish in `contrast-pairs-v3/audit`, with hidden labels.

## Gate (fixed in the research plan)
- 26 of 30 pairs clear (87%) by Claude's board reading with the timeout rubric.
- At least 3 finding kinds among the 30 pairs.
- Report the one-story drop count. Fewer than 100 quiet positions left: stop before reading pairs.
- Shrish audits a sample. Claude must match him on 90% of it. This part waits for his answers.
- Fail: stop contrasting pairs offline and report which story the picker missed.

## Arrival-only safe reach arm
- The G5i report suggested arrival-only safe reach for grade A. It changes A boards. The plan's fixes change B boards only, so the two do not overlap in code.
- Choice: no second arm in this build. The board reading flags each A board whose reaching piece lands in a losing trade. The card counts them, so a later plan can weigh the arm with numbers.

## Files
- `ml/src/premove_ml/contrast_pairs.py`, `ml/tests/test_contrast_pairs.py`.
- Docs: `ml/model-cards/concepts.md`, `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.
- `packages/chess-core` and `chess-core-py` do not change. The reach fixes live in the offline picker.

## Checks
- `uv run --package premove-ml python -m premove_ml.contrast_pairs --build --dump <main checkout>/ml/data/dumps/positions-v2`: writes `summary.json` with the drop counts and the gate.
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `packages/chess-core-py/tests` and `ml/tests` with `-p no:cacheprovider`: all pass.

## Size
About 150 changed lines of code and 80 of tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: the research plan's design only. No session item, no web code. Pass.
2. Fixed decisions: offline Python. The product engine build runs in Node for this check only. Pass.
3. Dependencies: none. python-chess, DuckDB and the npm Stockfish build exist already. Pass.
4. License: no engine code copied. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named in step 1, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: no flag for the arrival-only arm. Pass.
10. Plain language: each rule is one sentence. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build.

## Result (2026-12-14)
- Pool: 2891 positions, quiet filter as round 2, 4 pawn endings and 44 one-story boards dropped. 411 left.
- Gap between the two best moves: median 12 cp, 90th percentile 65 cp. 20 of 455 boards reach 100 cp.
- Wide reach removes 135 of 428 "no route" B grades. No B board failed the reading.
- Gate fail: 11 of 30 clear (37%) by the timeout reading. 4 kinds, pass.
- 13 of 19 unclear pairs reach by a losing trade on board A. 6 hold a bigger story on board A.
- No arrival-only arm: A boards that stay in safe reach read 10 of 16 clear, about 19 of 30 for a round.
- Decision (from the research plan): contrasting pairs stop offline. No audit for Shrish. Details: `ml/model-cards/concepts.md`, "Pair differential (G5h round 3)".

## Decisions for Shrish (after the build)
- Pairs stop offline as the gate says. Option A (recommended): park contrasting pairs. The concept-use plan (`research-c3-concept-use.md`) is next in the queue and tests whether engine lines use a concept, which also covers losing routes. Option B: the research loop writes a plan that grades A only when the engine's line plays the reach route.
