# ML workspace

Phase E work: data builds, baselines, models and model cards. The plan is in `docs/product/ml-plan.md`. The sessions are in `docs/product/phase-e-decisions.md`.

Code here runs on a laptop, on Kaggle or on the Oracle VM. Nothing here ships to users. The API and worker images never install this package. Decision record 0013 explains why.

## Layout

| Path | What it holds | In git |
|---|---|---|
| `src/premove_ml/` | Code: data builds, split rule, MLflow helpers | Yes |
| `tests/` | Unit tests on small synthetic files | Yes |
| `model-cards/` | One card per model. Copy `TEMPLATE.md` | Yes |
| `data/` | Downloads and built Parquet files | No |
| `mlruns/` | MLflow store: `mlflow.db` and `artifacts/` | No |

Later sessions add `experiments/` (one folder per experiment) and `notebooks/` (Kaggle only).

## Install

Run every command from the repo root.

1. Install uv and Python 3.13 (see the root `README.md`).
2. Install the workspace:

   ```
   uv sync
   ```

## Rebuild the puzzle data

```
uv run --package premove-ml python -m premove_ml.puzzles
```

The script does these steps:

1. Downloads `lichess_db_puzzle.csv.zst` (CC0) to `ml/data/raw/`. A partial download stays in a `.part` file and never replaces a complete one. The script skips the download if the file exists. Pass `--refresh` to download again.
2. Reads the compressed CSV with DuckDB and writes `ml/data/puzzles/puzzles.parquet`. No CSV file is written. A malformed row or a wrong header stops the build.
3. Checks the Parquet file. The row count equals the CSV row count. PuzzleId is never empty and never repeats. FEN and Moves are never empty.
4. Writes `ml/data/puzzles/manifest.json`: source sha256, size, Last-Modified, row count and split sizes.
5. Logs one MLflow run in the `data-puzzles` experiment.

To compare with the count on https://database.lichess.org/, pass it:

```
uv run --package premove-ml python -m premove_ml.puzzles --expected-rows 6157341
```

The script prints counts and the schema only. Never print puzzle rows into a Claude Code session. Use DuckDB summaries.

## Split rule v1

Each puzzle gets a fixed split from its PuzzleId: the first 8 hex digits of md5(PuzzleId), mod 100. Buckets 0 to 79 are train, 80 to 89 validation, 90 to 99 test.

- The rule is in `src/premove_ml/split.py`, in Python (`split_of`) and SQL (`SPLIT_SQL`). A test checks that both agree.
- A puzzle never changes split. New puzzles in a later download get a split by the same rule.
- Read the test split only for the final number in a model card.

## Look at runs

```
uv run --package premove-ml mlflow ui --backend-store-uri sqlite:///ml/mlruns/mlflow.db
```

Then open http://127.0.0.1:5000. MLflow is the working log. The model card is the record.

## Test

```
uv run pytest ml/tests -q --tb=short
uv run mypy ml/src ml/tests
```

CI runs both in the `ml` job when files in `ml/`, `pyproject.toml` or `uv.lock` change. CI never downloads data.
