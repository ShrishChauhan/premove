# Plan: G5k, king entry routes

- Status: built 2026-12-14. Gate fail. Self-reviewed, build thread, no Cowork step.
- Source: `plans/research-c3-king-activity.md` (cycle 3), with the cycle 4 note to use the SEE arrival test. Branch `feat/king-activity`.
- Problem: no detector covers king activity. G5e dropped an endgame king entry square (position 50, e4) from the hole rule.

## Facts checked before the plan
- The v6 EPD holds 70 STS11 "King Activity" positions, not 100. `theme_of` names them STS11.
- 41 of the 70 have queens off. That is above the research plan's line of 30, so the gate runs once, with the queens rule on.
- 63 of the 70 best moves are king moves. The lift compares against the other legal moves of the same positions.
- G5d position 50 (`r1b2r2/pp4Q1/4p2p/2b5/2B1k2P/4q3/PPP5/1K1R3R w - - 2 22`) has both queens on. Black's king already stands on e4. The note on it is a [Claude] note.

## Build
1. Tests first. Shared fixtures in `packages/chess-core/fixtures/concepts.json` under a new key `king`. The TypeScript test reads only `cases` and `reach`, so it does not change.
2. `king_reach(board, color, square)` in `premove_chess.concepts`. Breadth-first search, cap 4 (`KING_REACH_CAP`).
   - A stop is empty and no enemy piece or pawn attacks it. Attacks are counted with the king off its square.
   - The target is empty or holds an enemy pawn. The king must stand there safely: `_arrives_safely` from G5i, its king branch.
   - 0 when the king stands on the target. None past the cap.
3. `entry_squares(board, color)`: squares in the enemy half (relative rank 5 to 8) that are empty or hold an enemy pawn, with king reach 4 or less. The square is on an enemy pawn or a king step from one, or it is an enemy hole square.
   - Enemy hole square here: files c to f, the enemy's 3rd or 4th rank, an enemy pawn on an adjacent file, and none that can ever attack it. No piece or sparse-endgame rule, since kings matter most there.
4. `king_routes(board)`: none while a queen is on the board. For each side, a king step to an empty square or an undefended enemy pawn, where the king stands safely. The step counts when it lowers king reach to an entry square by one (r to r - 1, r from 1 to 4).
   - One finding per step: the entry square with the lowest reach after the step, then the lowest square. This keeps the list short.
   - Record `KingRoute(square, to, target, color)`. Sorted by square, then step.
5. STS: `MOVE_GAINS["STS11"]`: the move is a king route of the mover. STS11 joins the gated themes. It has no count, so a move gains only by its kind.
6. Findings: kind `king_route`, text "White king route e2-e3 to entry d4". Added to `findings`, the label guide and the independent rule check in `label_rounds`. The rule check runs its own search with python-chess only.
7. Label check: run the detector on the 50 G5d positions. Report the finding on position 50 and the count per position.

## Gate (fixed in the research plan, before any run)
1. STS11, gain rule as in G5f: best rate 40% or more and lift 3 or more, over all 70 positions.
2. Label check: G5d position 50 gets a `king_route` finding to e4.
- Pass both: queue the TypeScript port (PR 2), then `king_route` joins the coach's fact kinds in a later G row.
- Fail: keep `king_reach` in Python as a fact the coach can state ("the king reaches d5 in three moves"). No TypeScript port in this row.
- Expected before the run: check 2 cannot pass as written. Queens are on, and the king already stands on e4, so no king move lowers its reach. The run records it.
- No gate: the 41 queens-off positions alone, and the share of best moves that are king moves.

## Files
- `packages/chess-core-py/src/premove_chess/concepts.py`, `packages/chess-core-py/tests/test_concepts.py`, `packages/chess-core/fixtures/concepts.json`.
- `ml/src/premove_ml/sts_agreement.py`, `ml/tests/test_sts_agreement.py`.
- `ml/src/premove_ml/label_rounds.py`, `ml/tests/test_label_rounds.py`, `ml/labels/guide.md`.
- Docs: `ml/model-cards/concepts.md`, `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run --package premove-ml python -m premove_ml.sts_agreement`: STS11 row with the gate. Seconds.
- A one-off script in the job tmp folder reads the G5d label folder (read-only) and prints the position 50 findings.
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `packages/chess-core-py/tests` and `ml/tests` with `-p no:cacheprovider` and `--basetemp` in the worktree: all pass.
- `packages/chess-core`: `npx vitest run`, `npm run typecheck`, `npm run lint`, `npm run format:check` pass. The fixture file gains a key only.

## Size
About 150 changed lines of code, 150 of tests and 60 of fixture data. One PR.

## Self-review (docs/process/review-checklist.md)
1. Scope: Python port and the STS and label gates only. TypeScript waits for a pass. Pass.
2. Fixed decisions: offline Python, no engine, no web code. Pass.
3. Dependencies: none. Pass.
4. License: own search code. No engine or lila code copied. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: fixtures and tests come before the code. Each rule has a case and a counter-case. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: no option for queens on, since 41 positions qualify. Pass.
10. Plain language: reach, entry square and route are one sentence each. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build.

## Result (2026-12-14)
- Gate 1 fail: STS11 best rate 15.7% (11 of 70), other moves 0.8%, lift 20.6. Lift passes, rate fails.
- Gate 2 fail: position 50 gets no king route. Queens are on, and the king already stands on e4.
- No gate: queens off, 26.8% (11 of 41), lift 20.5. Against other king moves only, lift 2.5.
- Misses on the 41: 20 have no entry square within 4 king moves.
- Decision: `king_reach` stays in Python as a fact the coach can state. No TypeScript port. Details: `ml/model-cards/concepts.md`, "King routes (G5k)".

## Decisions for Shrish (after the build)
- `king_route` in the label sheet. Option A (recommended): keep it, so a later label round shows whether a coach would name it. It adds 22 findings on 9 of the 50 G5d positions. Option B: drop it from `findings` and the guide, and keep only `king_reach`.
