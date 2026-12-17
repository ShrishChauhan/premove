# Plan: c11a, combiner v2 (concept EBM), PR 1 of 2: three-board deltas and engine rows

- Status: PR 1 built 2026-12-18. Self-reviewed, build thread, no Cowork step.
- Source: `plans/research-c11-concept-ebm.md` (approved 2026-12-18), steps 1 to 4. Coach v3 step 3.
- Branch: `feat/concept-ebm`. PR 2 branches from main after PR 1 merges.

## Facts checked before the plan
- Dump positions v2, 2026-11: 168,223,593 train rows and 20,959,257 test rows in 96 shards.
- The dump has the Lichess eval before and after the played move. It has no best move and no line. The research plan says it has the best line. It does not.
- So the best move and both short lines need an engine. The H5 traces job did the same on Kaggle with apt Stockfish.
- `premove_chess.slides.findings` already lists every detector finding on a board, 13 kinds, both sides.
- `concepts.see` and `slides.material` exist. `win_chance.mover_drop` gives the gap from two stored evals.
- `shap` is not installed. `interpret` is not installed. lightgbm is.

## Split (over 400 lines in one PR)
- PR 1 (this plan, built now): `concept_delta` with tests first, the row builder, and the Kaggle job.
- PR 2 (after PR 1 merges): `concept_ebm.py`, the gates, the model card and the JSON export. It adds `interpret`.

## PR 1 build
1. Tests first: `packages/chess-core-py/tests/test_concept_delta.py`. Hand-built boards for each input, the zero row when the played move is best, and the quiet test.
2. `packages/chess-core-py/src/premove_chess/concept_delta.py`:
   - `delta_row(fen, played, best)`: the input row for one move. Each input is its value after the played move minus its value after the best move. The mover's view.
   - Concept inputs: for each of the 13 finding kinds, the count for the mover (`_own`) and the opponent (`_opp`). 26 inputs.
   - Tactical inputs: material, `see` (the largest exchange gain the opponent has on a mover piece), threats (opponent pieces the mover wins by exchange), check, king attackers for each king, mobility for each side.
   - Level inputs from the board before the move: pieces and phase.
   - `quiet(fen, line)`: no capture or check in the first 4 plies.
3. `ml/src/premove_ml/concept_rows.py`:
   - `--build` (laptop, DuckDB, 512 MB, 2 threads): candidates in md5(game_id:ply) order. 100,000 test, then 1,000,000 train, from ply 3, both evals present. Writes `c11-positions.parquet`. Prints counts only.
   - Run (Kaggle): per candidate, two searches of 20,000 nodes. The best line before the move, the reply line after it. The played line is the played move plus the reply line.
   - A row is quiet when both lines pass `quiet`. Quotas per split: 200,000 quiet and 200,000 other for train, 20,000 each for test. Candidates go in md5 order until the quotas fill.
   - Target `gap`: `mover_drop` from the stored Lichess evals. Stored signed. PR 2 clips it at 0.
   - Writes `rows.parquet` (inputs, gap, quiet, both lines as UCI text) and `manifest.json` (counts, quiet rate, engine, wall time). A time budget stops it cleanly before Kaggle's 12 hours.
4. `kaggle_run`: a `concept` job (apt Stockfish, its input dataset, `data --job concept`).
5. Laptop check with `--limit`, at most 2 workers, the product engine in Node.

## Deviation from the research plan
- The slide net-loss target (c8) is left out. Slides span 3 to 8 moves. These rows are single moves. Gate 1 reads the move gap only.

## PR 2 outline (its own plan section before any run)
- `ml/src/premove_ml/concept_ebm.py`: EBM regression on the 36 inputs, at most 10 pairwise terms, seed 11. Train rows only. Gap clipped to 0 to 100.
- Gates, fixed in c11 before any run:
  1. Fidelity: held-out quiet test rows. EBM R squared minus the R squared of an EBM on pieces, phase and `see` alone is 0.05 or more. Fail: stop.
  2. Labels: G5d and label round 2 findings. A finding's score is its kind and side term on the row of the engine's best move against a move that keeps the finding away. AUC 0.85 or more, and 0.05 or more over piece count.
  3. Audit: 120 read G6 rows. Keep rows whose concept term is in the top 2 terms. Agreement 24 of 30 on a fresh sample, bucket 13, seed 13.
- Challenger: LightGBM. SHAP is not installed, so it uses LightGBM's own per-row contributions (`pred_contrib`). It wins only with 0.03 more AUC on gate 2.
- Export: each term's bin edges and scores as JSON. Scoring is a sum of table reads.
- Model card `ml/model-cards/concept-ebm.md`.
- The gate 2 move choice is the one open design point. PR 2's plan fixes it before the first gate run.

## Files (PR 1)
- `packages/chess-core-py/src/premove_chess/concept_delta.py`, `packages/chess-core-py/tests/test_concept_delta.py`.
- `ml/src/premove_ml/concept_rows.py`, `ml/tests/test_concept_rows.py`, `ml/src/premove_ml/kaggle_run.py`.
- Docs: this plan, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- `uv run pytest packages/chess-core-py/tests/test_concept_delta.py ml/tests/test_concept_rows.py ml/tests/test_kaggle_run.py -q -p no:cacheprovider --basetemp <worktree tmp>`: all pass.
- `uv run --package premove-ml python -m premove_ml.concept_rows --build --dump-dir <positions-v2/2026-11>`: prints counts.
- `uv run --package premove-ml python -m premove_ml.concept_rows --limit 100 --workers 2 --engine node`: writes rows, prints the quiet rate.
- Kaggle: `kaggle_run data --job concept`, then `kaggle_run push --job concept`.

## Size
About 440 lines of code (docstrings included) and 200 of tests. Near the 400 line limit. Training already sits in PR 2, so this PR stays whole.

## Self-review (docs/process/review-checklist.md)
1. Scope: c11 steps 1 and 2 and the row half of step 3. Training waits for PR 2. Pass.
2. Fixed decisions: offline Python. The engine labels. No LLM. Long jobs on Kaggle. Pass.
3. Dependencies: none in PR 1. `interpret` (MIT) comes in PR 2, approved by c11. Pass.
4. License: own code. Stockfish runs as an apt binary on Kaggle and the product's npm build on the laptop. Pass.
5. Security: no endpoint, no secret. The Kaggle token stays with the CLI. Pass.
6. Tests: chess logic tests come first. Row builder tests use a fake engine. Pass.
7. Done means: each check has a command and a result. Pass.
8. Size: about 440 code lines, near the limit. The split already moved training out. Pass with a note.
9. No speculative code: no export, no training, no coach wiring. Pass.
10. Plain language: each input is one sentence. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build.

## Result (PR 1, 2026-12-18)
- `--build`: 100,000 test and 1,000,000 train candidates in about 4 minutes. Test comes first in the file, so an early stop keeps held-out rows.
- Laptop `--limit 50`, 2 workers, the product engine in Node: 4,000 candidates in about 5 minutes. 29% are quiet. The quotas need about 690,000 train candidates.
- `delta_row` costs about 2 ms per move. The engine sets the run time.
- The full run is the Kaggle `concept` job. Gates run in PR 2.
