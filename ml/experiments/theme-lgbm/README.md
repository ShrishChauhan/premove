# Experiment: LightGBM theme models (E2b)

Plan: `plans/start-session-e2b-from-mighty-thunder.md`. Results: `ml/model-cards/theme-classifier.md`.

## Steps

Run every command from the repo root, in this order.

1. Build the features (E2a), if `ml/data/features/theme-v1/` is missing. See `ml/README.md`.
2. Train and score validation:

   ```
   uv run --package premove-ml python -m premove_ml.theme_lgbm train
   ```

3. Score the rules on test, once:

   ```
   uv run --package premove-ml python -m premove_ml.theme_eval --split test
   ```

4. Score LightGBM on test, once:

   ```
   uv run --package premove-ml python -m premove_ml.theme_lgbm score --split test --final
   ```

5. Score the hand-labeled check:

   ```
   uv run --package premove-ml python -m premove_ml.hand_check score
   ```

## The hand-labeled sheet

`hand-labels.csv` holds 100 positions before a judged move of the fixture user `thibault`. `hand_check sheet` made it. It fetched the 50 fixture games once from Lichess with their analysis, because the committed fixture dropped the best lines. It took judged moves that have a Lichess best line: blunders first, then mistakes, then inaccuracies. The user has 118 such blunders, so all 100 rows are blunders. The pick does not look at the line, so quiet lines stay in.

Each row holds the position (`fen`, user to move), the Lichess best line in UCI cut to 4 user moves (`line`) and a link to the game (`url`).

How the labels were made:

1. Claude Code wrote `draft_labels` and `draft_reason` from the board and the line. No rule or model ran on these rows before.
2. Shrish opened each position on Lichess and wrote the final value in `labels`: themes separated by spaces, or `none`.
3. `changed` is `yes` where he disagreed with the draft. He changed 2 of 100 rows (81 and 99).

`hand_check sheet` refuses to overwrite the labeled file. `--force` writes a fresh sheet with empty labels.
