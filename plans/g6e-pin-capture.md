# Plan: G6e pin capture, drop pins the pinned piece breaks by taking the pinner

- Status: built 2026-12-15, pin read pass (50 of 50). Self-reviewed. Build thread, no Cowork step.
- Source: `plans/g6d-pin-scope.md`, "Decisions for Shrish (after the read)", option 1.
- Branch `feat/pin-capture`.
- Problem: the G6d pin read found 39 real king pins of 50. The pass mark is 40. All 11 false pins share one cause. The pinned side is to move, and the pinned piece takes the pinner along the line for a gain or an even trade.

## The rule (fixed before the build)
A pin that passes every G6d test is dropped when both hold:
1. The pinned side is to move.
2. The pinned piece can take the pinner and lose no material after SEE. This is the `_taken` test that forks and skewers use, limited to captures by the pinned piece.

Notes on the rule:
- A capture of the pinner moves along the line, so it is legal even for a pin to the king.
- Other pieces that take the pinner do not drop the pin. The task names the pinned piece only.
- With the other side to move, the pin stays. The pinner's side can still use it.
- The coach states pins a move creates. After such a move the pinned side is to move. So the rule applies to every created pin.

## Product facts that change
- `pin` drops pins the pinned piece breaks by taking the pinner for free or for an even trade.
- The coach cache key holds the fact texts. No version bump.

## Build
1. Tests first.
   - Shared fixtures in `packages/chess-core/fixtures/relations.json`: the 11 false pins of the G6d read, each as the board after the pinning move. Each one expects no pin from that pinner. A scratch script rebuilds the boards from the puzzle file with DuckDB and writes expected outputs from the Python port. Each new case is checked by hand against `pin-read.csv`.
   - Two hand-made cases: a pin where the pinned rook takes a defended rook pinner for an even trade (dropped), and the same board with the other side to move (kept).
   - `test_relations.py`: one test for the drop and one for the side to move.
2. Python `pins` in `relations.py`: `_taken` gains an optional `by` square. Then TypeScript `pins` and `takenOn` in `relations.ts`. Both pass the shared file.
3. Rerun the G6b check on the same 2,000 puzzles, seed 7, same strata. Report before (G6d code) and after for every fact. No tuning after the rerun.
4. Fresh pin read, below.

## Pin read (rule fixed before reading, same rule as G6d)
- Pool: train-split puzzles without the pin theme, in `hash(PuzzleId || '8')` order. Skip the 50 G6d read puzzles. Keep a puzzle when a created pin to the king fires on any solver move under the G6e code.
- Draw: the first 50 kept puzzles in that order. One pin per puzzle: the first pin to the king in solver-move order.
- Each item shows the board after the pinning move, the solver line in SAN, the themes and the pin text.
- Real pin: on the board after the move, the pinned piece cannot leave the line without exposing its king. It also cannot take the pinner and come out even or ahead. Otherwise the pin is not real.
- Matters: the line uses the pin. The pinned piece is taken or attacked again, or it cannot recapture or defend a square the line needs. Otherwise the pin is incidental.
- Claude judges each item by hand and writes `real` and `matters` per item to `ml/data/puzzle-themes-v1/pin-read-g6e.csv` (gitignored).
- Pass: 40 or more of 50 are real pins. Then pin is recorded as limited in scope: the fact states pins a move creates, not pins the line uses. The theme gate stays for fork and skewer.
- Fail: fewer than 40 real pins. The cause goes to Shrish with options.

## Gate (G6b, unchanged)
- Fork, pin and skewer facts agree with their theme on 80% or more of tagged puzzles, any solver move.
- They fire on 10% or less of untagged puzzles.
- Pin is expected to fail the gate still. The read decides its scope.

## Files
- `packages/chess-core-py/src/premove_chess/relations.py`, `packages/chess-core/src/relations.ts`.
- `packages/chess-core/fixtures/relations.json`, `packages/chess-core-py/tests/test_relations.py`.
- Tests whose positions hold a pin the pinned piece breaks, if any fail.
- Docs: `ml/model-cards/coach-eval.md`, `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `packages/chess-core-py/tests`, the affected `ml/tests` and the pure API coach tests, `-p no:cacheprovider`, `--basetemp` in the worktree: all pass.
- In `packages/chess-core`: `npx vitest run`, `npm run typecheck`, `npm run lint`, `npm run format:check`: clean.
- The rerun writes `ml/data/puzzle-themes-v1/agreement.json`. Target: under 10 minutes.

## Size
About 20 changed lines of code, 30 of tests, plus fixture JSON.

## Self-review (docs/process/review-checklist.md)
1. Scope: one pin rule, one rerun, one read. No other fact change. Pass.
2. Fixed decisions: the facts stay engine-free rules. Both ports stay in step. Pass.
3. Dependencies: none. Pass.
4. License: no Lichess code read or copied. Puzzles and themes come from the CC0 data file. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named in build step 1, written before the code. Pass.
7. Done means: each check has a command and a target. The read has a pass mark. Pass.
8. Size: well under 400 lines. Pass.
9. No speculative code: the rule answers the 11 counted false pins. Pass.
10. Plain language: the rule is two sentences. Pass.
11. Docs: named above. Pass.
- Risk: the rule reuses `_taken`, which takes the best first capture by the pinned piece. A capture that wins the pinner but loses more after SEE keeps the pin. That matches the read's real-pin rule.

## Decisions for Shrish
- None before the build. Option 1 was chosen after the G6d read.

## Result (2026-12-15)
- All 11 false pins of the G6d read are now shared fixtures. The rule drops each of them. Both ports pass.
- Before is the G6d result on the same 2,000 puzzles. Other facts do not move.
- Pin, any move: tagged 51.2% (175 of 342), was 56.4%. Untagged 10.4% (172 of 1,658), was 11.8%.
- Pin, first move: tagged 29.8%, was 34.2%. Untagged 5.8%, was 6.5%.
- Puzzles with 1,000 plays or more: pin 54.3% tagged and 10.5% untagged, was 61.2% and 12.0%.
- Gate: fail on pin, both rates. Fork and skewer still pass.
- Untagged pin hits: 85 pin to the king, 66 to a rook, 26 to a queen. A puzzle can count twice.
- No tuning after the rerun.

## Pin read result (2026-12-15)
- Pool: 1,251 untagged puzzles scanned in seed 8 order, G6d read puzzles skipped. The first 50 with a created king pin were kept.
- Real pins: 50 of 50. The pass mark is 40. Read: pass.
- No pinned piece can take its pinner. Pawns on a file may still push along it, which keeps them on the line.
- Matters to the solution: 7 of 50. The line attacks the pinned piece again in 3, takes it in 1, and uses a block or recapture it cannot make in 3.
- The other 43 are true pins the solution does not use. The theme skips them.
- Verdicts: `ml/data/puzzle-themes-v1/pin-read-g6e.csv` (gitignored). The read script lived in the job scratch folder.
- Pin is now recorded as limited in scope. The fact states pins a move creates, not pins the line uses. The theme gate stays for fork and skewer.
