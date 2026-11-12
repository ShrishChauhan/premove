# Experiment: blunder risk (E6)

Plan: `plans/start-session-e6-from-immutable-thunder.md`. Results: `ml/model-cards/blunder-risk.md`.

## Data

The experiment reuses the E5 line search sample in `ml/data/think/lines-v1/2026-10/`. It needs no new engine run. The sample keeps no Lichess evals, so a label job joins each sample row to its dump row and applies the product blunder rule.

## Steps

Run every command from the repo root, in this order. The E4 dump shards and the E5 line search shards must exist. See `ml/experiments/think-time/README.md`.

1. Label the sample, about 2 minutes. One DuckDB scan of the dump shards, under 512 MB:

   ```
   uv run --package premove-ml python -m premove_ml.blunder_labels --month 2026-10
   ```

   It writes `ml/data/blunder/labels-v1/2026-10/` with one Parquet file per split and `manifest.json`.

2. Fit both baselines and both LightGBM variants, then score validation, in under a minute:

   ```
   uv run --package premove-ml python -m premove_ml.blunder_risk train
   ```

3. Score test, once, for the model card. The bootstrap takes about 30 seconds:

   ```
   uv run --package premove-ml python -m premove_ml.blunder_risk score --split test --final
   ```

Reports go to `ml/data/eval/blunder-risk-<split>.json`. The models go to `ml/data/models/blunder-lgbm-v1/`.
