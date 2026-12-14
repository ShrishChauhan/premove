# Plan: G5l label round 2, aimed at unused findings

- Status: built 2026-12-14. Self-reviewed. Build thread, no Cowork step.
- Source: G5j result (`plans/g5j-concept-use.md`, option A). Method: `plans/research-c1-label-rounds.md`, `ml/labels/guide.md`.
- Branch `feat/label-round-2`.
- Problem: relevance work waits until a label round adds 30 or more not-meaningful findings. All 29 known ones have use score 0. A round that leans on use-0 findings should find more fast.

## Round design (fixed before the run)
1. Positions: the dump as `contrast_pairs.load_positions` reads it (2026-11, rapid, ply 16 on, one per game, 3000 rows). Drop the 50 G5d positions. Shuffle with seed 12 and take the first 50.
2. Claude labels every detector finding with `label_rounds.auto_label`: pass 1 rule check, pass 2 meaning heuristics.
3. Use score for each finding of the six G5j kinds and for levers: `concept_use.use_score` on depth 12, MultiPV 3 lines, new game per search. The product engine via `think_lines.open_engine`, 2 engines. The main checkout's `node_modules` stays read-only.
4. Claude's board reading: for every hole, outpost, open file and half-open file, Claude reads the board and writes meaningful or not meaningful with a reason. Stored as `review.json`, like the G5h review.
5. Target: 30 or more not meaningful by Claude's reading. Fewer after 50 positions: add the next 25 of the shuffled list once, then stop.
6. Shrish's sample: `label_rounds.sample` at the round 2 rate (20% per kind, at least 3, every unsure label). Then a weighted cut to 40 items. A use-0 finding of the square and file kinds weighs 4, every other finding 1. Claude's labels stay hidden until he answers.
7. Output: `<main checkout>/ml/data/label-round-2`: `labels.csv` with a use column, `review.json`, `summary.json` and the `audit` folder for the portal. Nothing else goes into the main checkout.

## Build
1. Tests first in `ml/tests/test_label_rounds.py`: the cut keeps the size, favours use-0 square and file findings, and stays fixed for a seed. In `ml/tests/test_label_round_use.py`: the lever and square findings parse to the right square, and a line that lands on a hole scores.
2. `label_rounds.sample` takes an optional `size`. Above it, the weighted cut keeps `size` items.
3. New module `premove_ml.label_round_use`: positions from the dump, auto-labels, use scores, the sample, and a summary with counts by kind. It reads `review.json` when present and adds Claude's count.
4. `sts_agreement._sheet_fens` takes the dump folder, so a worktree can name the main checkout's dump.

## Choices
- The 20% rate over 859 findings gives about 180 items. The cut to 40 keeps Shrish's time near one sitting. Kappa per kind then rests on few items, and some unsure labels drop. The round's aim is meaning, not the verdict gate.
- Claude's board reading can overrule the heuristics. The summary reports both counts.
- Use scores cover the six G5j kinds and levers only. Other kinds have no use rule.

## Files
- `ml/src/premove_ml/label_rounds.py`, `ml/src/premove_ml/label_round_use.py`, `ml/src/premove_ml/sts_agreement.py`.
- `ml/tests/test_label_rounds.py`, `ml/tests/test_label_round_use.py`.
- Docs: `ml/model-cards/concepts.md`, `plans/research-queue.md`, `docs/product/design-notes.md`, `docs/process/session-log.md`.

## Checks
- `uv run --package premove-ml python -m premove_ml.label_round_use --dump <main>/ml/data/dumps/positions-v2 --engine <main>/node_modules/stockfish/bin/stockfish-19-lite-single.js --out <main>/ml/data/label-round-2`: writes the folder. Target: under 10 minutes.
- `uv run ruff format`, `uv run ruff check`, `uv run mypy ml/src ml/tests packages/chess-core-py`: clean.
- pytest for `ml/tests` with `-p no:cacheprovider`: all pass.

## Size
About 120 changed lines of code and 60 of tests.

## Self-review (docs/process/review-checklist.md)
1. Scope: one label round and the sampler cut. No relevance gate, no coach change. Pass.
2. Fixed decisions: offline Python. The product engine runs in Node for this check only. Pass.
3. Dependencies: none. Pass.
4. License: no engine code copied. Pass.
5. Security: no endpoint, no secret. Pass.
6. Tests: named in build step 1, written before the code. Pass.
7. Done means: each check has a command and a target. Pass.
8. Size: under 400 lines. Pass.
9. No speculative code: the `size` option serves this round. Pass.
10. Plain language: each step is one sentence or two. Pass.
11. Docs: named above. Pass.

## Decisions for Shrish
- None before the build.

## Result (2026-12-14)
- 50 positions, 901 findings over 16 kinds. Pass 1 agrees with the detectors on all. 34 unsure.
- 335 square and file findings: 78 holes, 53 outposts, 106 open files, 98 half-open files. 183 have use score 0.
- Claude's board reading marks 171 not meaningful. Target 30 met, so no extra positions.
- The reading overrules the heuristics on 115 findings, 101 of them toward not meaningful.
- Use AUC against the reading: 0.73. 44 not-meaningful findings have use above 0, mostly files in endings.
- Shrish's sample: 40 items, 21 of them use-0 square or file findings. Folder: `ml/data/label-round-2/audit` in the main checkout.
- Engine and labels: 4 minutes with 2 engines. Most of it is the dump read.
- Details: `ml/model-cards/concepts.md`, "Label round 2 (G5l)".

## Decisions for Shrish (after the build)
- Answer the 40-item sample in the portal. Add a "not meaningful" note where it applies.
- After scoring, a G5j-style use gate can rerun on these 335 labels. Recommended: wait for the sample score first.
