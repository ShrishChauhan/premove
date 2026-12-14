# Plan: G6b puzzle themes as a second key for relation facts

- Status: built 2026-12-14, gate fail. Self-reviewed. Build thread, no Cowork step.
- Source: `plans/research-c7-puzzle-themes.md`, all five design steps.
- Branch `feat/puzzle-themes`.
- Problem: the fact graph's two-key rule asks for a check that shares no code with the fact builder. Lichess puzzle themes (CC0) tag fork, pin, skewer and other tactics per puzzle. Do our relation facts agree with them?

## Puzzle format
- The puzzle FEN is the position before the opponent's last move. `Moves[0]` is that move.
- The solver's first move is `Moves[1]`. `premove_chess.themes.puzzle_start` already plays `Moves[0]`.
- Solver moves are `Moves[1]`, `Moves[3]` and so on. Opponent replies are skipped.

## Fact kinds and themes (fixed before any run)
| Our fact | Puzzle themes | Fact rule |
|---|---|---|
| fork | fork | the fact graph's fork reason fires for the move |
| pin | pin | the fact graph's pin reason fires |
| skewer | skewer | the fact graph's skewer reason fires |
| discovered | discoveredAttack | the fact graph's discovered reason fires |
| overloaded | deflection, capturingDefender | the fact graph's overloaded reason fires |
| hanging | hangingPiece | the move captures a piece in `relations.hanging` of the position before it |
- The facts come from `coach_facts._reasons`, the fact graph's own reason builder. No engine runs.
- Hanging has no move reason in the fact graph. Its fact rule uses `relations.hanging`, as the fact graph does after a move.
- The data has no `overloading` theme. Deflection and capturing the defender stand in for it.

## Sample (fixed before any run)
1. Source: `<main checkout>/ml/data/puzzles/puzzles.parquet`, read-only, DuckDB with a 1 GB memory limit and 2 threads. Train split only.
2. Rating bands: under 1200, 1200 to 1599, 1600 to 1999, 2000 and up.
3. Strata: six theme kinds times four bands, 75 puzzles each (1,800). Then 50 per band with no rule (200). Total 2,000.
4. Order inside a stratum: `hash(PuzzleId || seed)`, seed 7. A puzzle drawn for one stratum is skipped in the next. Strata fill in table order.

## Agreement (fixed before any run)
- Tagged rate: puzzles with the kind's theme where the fact fires.
- Untagged rate: puzzles without the kind's theme where the fact fires. All 2,000 puzzles count.
- Each rate twice: on the first solver move, and on any solver move. The gate uses any move, as the research plan's risk section says. First-move rates are reported apart.
- The same table again for puzzles with 1,000 plays or more.

## Read sheet
- Per kind, 50 disagreements: 25 misses (theme, no fact on any move) and 25 extras (fact on any move, no theme). A short side is filled from the other.
- Each item shows the board, the solver line in SAN, the themes and our fact details.
- Claude reads each one and writes a verdict: `theme` (theme wrong), `fact` (our fact wrong), `scope` (both right, they name different things) or `unclear`.

## Gate (from the research plan, fixed before any run)
- Fork, pin and skewer facts agree with their theme on 80% or more of tagged puzzles, and fire on 10% or less of untagged ones.
- Of 50 read disagreements per kind, at least 30 have a clear verdict. Report how many blame the theme and how many blame our fact.
- Pass: puzzle themes become the second key for tactic facts, and the mapped labels join the combiner's training data.
- Fail: report the misses. A fact at fault gets a fix list per kind here. The fixes are not built in this PR.

## Mapped labels
- One line per sampled puzzle in `labels.jsonl`: id, rating, band, plays, popularity, themes, our facts per move, and our tags from the research plan's map.
- Map: fork, pin, skewer, discoveredAttack, hangingPiece to the fact of the same kind. capturingDefender, deflection, attraction to overloaded. mate, mateInN and named mates to mate. kingsideAttack, queensideAttack, exposedKing to king safety. advancedPawn, promotion, underPromotion to passed pawn. defensiveMove to threat stopped. quietMove to quiet. trappedPiece and zugzwang to gap.

## Build
1. Test first: `ml/tests/test_puzzle_theme_check.py`. Tests: solver moves skip the opponent, a known fork position fires fork, a hanging capture fires hanging, the theme map, agreement counts on a tiny table, and the stratified draw on a tiny parquet written by DuckDB.
2. New module `premove_ml.puzzle_theme_check`: draw, facts per solver move, agreement table, read sheet, labels.
3. Verdicts: Claude writes `verdicts.csv` by hand after reading the sheet. No code judges.
4. Output: `ml/data/puzzle-themes-v1/` in the worktree (gitignored): `labels.jsonl`, `agreement.json`, `readsheet.md`, `verdicts.csv`.

## Files
- `ml/src/premove_ml/puzzle_theme_check.py`, `ml/tests/test_puzzle_theme_check.py`.
- Docs: `ml/model-cards/coach-eval.md` ("Puzzle themes (G6b)"), `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run --package premove-ml python -I -m premove_ml.puzzle_theme_check --puzzles <main>/ml/data/puzzles/puzzles.parquet --out ml/data/puzzle-themes-v1`: writes the four files. Target: under 10 minutes.
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `ml/tests` with `-p no:cacheprovider` and `--basetemp` inside the worktree: all pass.

## Size
About 200 changed lines of code and 90 of tests. Built: 259 of code and 103 of tests. The read sheet and the verdict file added about 50.

## Self-review (docs/process/review-checklist.md)
1. Scope: the research plan's five steps only. No fact fixes, no fact graph change. Pass.
2. Fixed decisions: offline Python, no engine. Nothing reaches the product. Pass.
3. Dependencies: none. DuckDB and python-chess exist already. Pass.
4. License: puzzle data is CC0. No Lichess code read or copied. The themes come from the data file. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named in build step 1, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 300 lines. Pass.
9. No speculative code: the module serves this check only. Pass.
10. Plain language: each step is one or two sentences. Pass.
11. Docs: named above. Pass.
- Note: the module imports the private `_reasons` from `coach_facts`. That keeps our facts exactly as the fact graph builds them. A public name would change chess-core for one offline check.

## Decisions for Shrish
- None before the build. The research plan is approved under the autonomy grant.

## Changes during the build
- The read sheet draws from a fixed shuffle of the sample, seed 7. In sample order, every fork extra came from the pin stratum.
- Hanging disagreements use the first solver move only. On any move, 78% of untagged puzzles fire, because later captures in a won line take loose pieces.
- A rerun keeps `verdicts.csv`, so the hand verdicts survive.

## Result (2026-12-14)
- Gate: fail. Agreement on any solver move, tagged and untagged:
  - fork 57.5% (208 of 362) and 6.6%. Tagged fails.
  - pin 64.6% (221 of 342) and 24.9%. Both fail.
  - skewer 97.7% (298 of 305) and 15.1%. Untagged fails.
  - First-move rates: fork 32.3%, pin 38.9%, skewer 55.7%.
- Read rule: pass for every kind. Clear verdicts: fork 49, pin 48, skewer 45, discovered 50, overloaded 50, hanging 50.
- Blame (fact wrong, theme wrong, scope, unclear): fork 29, 6, 14, 1. Pin 21, 2, 25, 2. Skewer 29, 9, 7, 5. Discovered 30, 4, 16, 0. Overloaded 4, 3, 43, 0. Hanging 13, 10, 27, 0.
- Puzzles with 1,000 plays or more show the same rates. Player votes are not the cause.
- Details: `ml/model-cards/coach-eval.md`, "Puzzle themes (G6b)".

## Fix list per fact (not built here)
- Fork:
  1. In `forks`, count a target as loose when the forker's side could win it on its next move, also when the other side is in check. Today `threatened` returns nothing in check, so 24 of 25 read misses were checking forks.
  2. Drop a fork when the forker can be taken for free or for an even trade. 5 extras forked and were captured at once.
- Pin:
  1. Add a "uses pin" fact: a pin that exists before the move, or that the reply creates, where the pinned piece cannot recapture or defend. 22 of 25 misses were such pins.
  2. Drop pins of a pawn, and pins that win or hold nothing. 21 of 25 extras pinned a pawn to a piece with no gain.
- Skewer:
  1. Require the piece behind to be a non-pawn that the slider wins after the front piece moves.
  2. Drop skewers on a mating move or by a slider taken at once.
  3. Allow an equal-value front piece when the piece behind is loose. 2 misses were rook to rook and queen to queen.
- Discovered:
  1. Same check cause as fork in `discovered`: 18 of 25 misses were discovering moves with check.
  2. Count pawn targets when the opened line wins the pawn with check or mate. 6 misses.
  3. Drop mutual attacks, where the target can take the opened slider. 6 extras.
- Overloaded: no fix to the fact. Drop the map from deflection and capturing the defender to overloaded. A deflection fact is a new kind for a later plan.
- Hanging: skip a recapture after the opponent's capture on the same square, as the theme does. 13 of 50 extras were trades.
- Map: add discoveredCheck to the discovered kind. 6 discovered extras were discovered checks.

## Decisions for Shrish (after the build)
- None now. The gate failed, so nothing ships. The fix list needs a plan of its own. The research loop can queue it.
