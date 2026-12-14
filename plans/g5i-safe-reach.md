# Plan: G5i, safe reach

- Status: built 2026-12-14. Self-reviewed, build thread, no Cowork step.
- Source: `plans/research-c4-safe-reach.md` (cycle 4). Branch `feat/safe-reach`. This is its PR 1, Python only.
- Problem: reach counts a piece that lands only to be lost. Shrish's pair 27: a queen takes a2, and a rook takes the queen back.

## Build
1. Tests first. Shared fixtures in `packages/chess-core/fixtures/concepts.json`, keys `see` and `safe_reach`. The TypeScript port reads them in PR 2.
2. `see(board, square, color)` in `premove_chess.concepts`. Swap algorithm with x-rays, values 1, 3, 3, 5, 9. The king takes last and never onto an attacked square. Pins are ignored.
3. `_arrives_safely`: a capture must pay for the piece it takes. An empty square must give the enemy no winning capture.
4. `safe` keyword on `square_reach`, `file_reach`, `usable_open_files`, `usable_half_open_files` and `knight_routes`. Off by default, so both ports keep their output.
5. With `safe`, every route stop and the last square pass `_arrives_safely` in place of the pawn test.
6. `contrast_pairs`: `_found` and `_pawn_reach` take `safe`. The king takes only an undefended pawn.
7. `premove_ml.safe_reach_check` runs the four gates and writes `ml/data/safe-reach-v1`.
8. Engine route check: the mover plays the route while the opponent passes. Depth 12, 2 engines. Start and end both have the opponent to move. A drop of 150 cp or more is unsafe.

## Gate (fixed in the research plan)
1. Shrish's 18 pairs: pair 27 regrades. Count his unclear pairs that change grade.
2. Pairs both Shrish and Claude marked clear: 90% keep their grade.
3. 200 sampled reach findings: SEE-safe agrees with the engine route check on 85% or more.
4. STS3 with safe routes passes. The G5d hole and outpost check adds at most 1 meaningful drop at reach 2.
- Pass: queue PR 2 (TypeScript port, defaults on). Fail: safe reach stays an offline option.

## Files
- `packages/chess-core-py/src/premove_chess/concepts.py`, `packages/chess-core-py/tests/test_concepts.py`, `packages/chess-core/fixtures/concepts.json`.
- `ml/src/premove_ml/contrast_pairs.py`, `ml/tests/test_contrast_pairs.py`.
- `ml/src/premove_ml/safe_reach_check.py`, `ml/tests/test_safe_reach_check.py`.
- Docs: `ml/model-cards/concepts.md`, `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.
- `label_rounds.py` does not change. No detector output changes while `safe` is off.

## Checks
- `uv run --package premove-ml python -m premove_ml.safe_reach_check --pairs <main checkout>/ml/data/contrast-pairs-v1 --labels <main checkout>/ml/data/sts/label-audit-v1 --dump <main checkout>/ml/data/dumps/positions-v2`: the report lists each gate.
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `packages/chess-core-py/tests` and `ml/tests` with `-p no:cacheprovider`: all pass.
- In `packages/chess-core`: `npx vitest run`, `npm run typecheck`, `npm run lint`, `npm run format:check`: pass. The fixture file gains keys only.

## Size
About 420 changed lines of code and tests, plus 115 lines of fixture data. The check script is 260 of them. It is offline and records the gate, so it stays in this PR.

## Self-review (docs/process/review-checklist.md)
1. Scope: PR 1 of the research plan only. No TypeScript port, no web code. Pass.
2. Fixed decisions: offline Python. The product engine build runs in Node for calibration only. Pass.
3. Dependencies: none. python-chess, DuckDB and the npm Stockfish build exist already. Pass.
4. License: SEE is written from the swap algorithm description. No engine code copied. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: fixtures and tests written before the code. Inversion cases and controls as the research plan lists. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: slightly over 400 lines with the check script. Noted above. Pass with a note.
9. No speculative code: `safe` is off by default and serves the gate run. Pass.
10. Plain language: SEE and the arrival test are one sentence each. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build.
