# ML workspace

Phase E work: data builds, baselines, models and model cards. The plan is in `docs/product/ml-plan.md`. The sessions are in `docs/product/phase-e-decisions.md`.

Code here runs on a laptop, on Kaggle or on the Oracle VM. Nothing here ships to users. The API and worker images never install this package. Decision record 0013 explains why.

## Layout

| Path | What it holds | In git |
|---|---|---|
| `src/premove_ml/` | Code for every Phase E step: data builds, split rule, MLflow helpers, models, ONNX export, coach eval. Theme rules and coach facts live in `packages/chess-core-py` | Yes |
| `tests/` | Unit tests on small synthetic files | Yes |
| `model-cards/` | One card per model. Copy `TEMPLATE.md` | Yes |
| `kaggle/` | `kernel.py`, the script the Kaggle kernel runs | Yes |
| `experiments/` | Step lists and small hand-made inputs for theme-lgbm, think-time and blunder-risk. The coach eval steps are in this README and its card | Yes |
| `data/` | Downloads and built Parquet files. `data/eval/` holds scoring reports, `data/models/` trained models | No |
| `mlruns/` | MLflow store: `mlflow.db` and `artifacts/` | No |

## Install

Run every command from the repo root.

1. Install uv and Python 3.13 (see the root `README.md`).
2. Install the workspace:

   ```
   uv sync
   ```

3. A fresh Windows needs the current Microsoft Visual C++ Redistributable (x64). LightGBM and onnxruntime crash with an old `msvcp140.dll` in `System32`. An install with winget can leave an old `msvcp140.dll` in place. Run a repair of the Redistributable, then check that the file version is 14.5 or later.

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

### Data snapshot

Lichess updates the puzzle file every month. The model cards cite the October 2026 file: sha256 `76335bfa7d7c4a7f93c1366d81549e53951ebb79dd43d34904cab8f22d962f8d`, 6,157,341 rows. A fresh download gets the current month. Row counts and scores then differ slightly from the cards. This is expected. Compare your `manifest.json` with the sha256 above to see which file you have.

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

## Puzzle format

`FEN` is the position before the opponent's last move. The first move in `Moves` is that move. The rest is the solution. The solver is the side to move after the first move. The theme rules run on the position after the first move.

## Export the puzzle table

```
uv run --package premove-ml python -m premove_ml.puzzle_table
```

Writes `ml/data/puzzles/puzzle_table.parquet` for the session generator (D4). It holds all puzzles of all splits. Columns: `puzzle_id`, `fen`, `moves`, `rating`, `rating_deviation`, `popularity`, `nb_plays`, `themes` (list), `opening_tags` (list). FEN and moves keep the Lichess form. The script checks that the row count equals the source.

## Export the puzzle catalog

```
uv run --package premove-ml python -m premove_ml.puzzle_catalog
```

Writes `ml/data/puzzles/puzzle_catalog.csv.gz` from the puzzle table. The API loads it into the `lichess_puzzles` table. Filter: rating deviation at most 80, popularity at least 90, at least 500 plays. That keeps 1,680,481 of 6,157,341 puzzles. Columns: `puzzle_id`, `fen`, `moves`, `rating`, `rating_deviation`, `popularity`, `nb_plays`, `themes`. Moves and themes are Postgres array literals. Opening tags are dropped. The file stays out of git.

Load it from the repo root, with Postgres up:

```
uv run --package premove-api python -m premove.puzzles.load ml/data/puzzles/puzzle_catalog.csv.gz --sample 50000
```

Local dev loads a sample of 50,000, picked by a stable hash of the puzzle ID. The deploy loads the full file once. A rerun updates changed rows and keeps the rest.

## Score the theme rules

```
uv run --package premove-ml python -m premove_ml.theme_eval --limit 20000
uv run --package premove-ml python -m premove_ml.theme_eval --misses 20
```

1. The rules in `packages/chess-core-py/src/premove_chess/themes.py` tag every puzzle of the validation split. `--split` picks another split.
2. Each of the 10 themes gets precision, recall and F1 against the Lichess themes. Every puzzle counts, also those with none of the 10 themes.
3. `--limit N` scores a fixed sample: the first N puzzles by md5 of PuzzleId. Use it while you change a rule. A full validation run takes about 20 minutes.
4. The script prints a progress line every 50,000 puzzles, then the F1 table.
5. It writes `ml/data/eval/theme-rules-<split>.json`: counts, scores, the rules version, the git commit and overlap counts (predicted theme against true theme). A rerun overwrites the file, also a `--limit` run after a full run. Copy the file first to keep it.
6. `--misses N` writes up to N puzzle ids per theme for false positives and false negatives to `ml/data/eval/theme-rules-misses.json`. Open an id at `https://lichess.org/training/<id>`. Never print those puzzles into a Claude Code session.
7. It logs one MLflow run in the `theme-rules` experiment.

Change a rule after a full run, and bump `RULES_VERSION` in `premove_chess/themes.py`. Read the test split only for the final number in a model card.

## Features v1

`src/premove_ml/features.py` turns one puzzle into 53 integer features for the theme classifier.

- `puzzle_features(fen, moves)` plays `Moves[0]` first, like `tag_puzzle`.
- `line_features(board, line)` takes a position with the solver to move and a UCI line.
- `FEATURE_COLUMNS` names the columns in order. The model card lists what they measure.
- Change a feature and bump `FEATURES_VERSION`. Shards of different versions never mix.

E2b trains only on `FEATURE_COLUMNS`, optionally plus the rule flags. Puzzle id, split, rating and labels are metadata, never features.

## Build the theme features

```
uv run --package premove-ml python -m premove_ml.theme_features --limit 500
```

The job computes `puzzle_features` and `tag_puzzle` for every puzzle of all three splits.

1. Each split is cut into shards by md5 of PuzzleId: train 48, validation 6, test 6. A shard holds about 100,000 puzzles.
2. Each shard becomes `ml/data/features/theme-v1/<split>/shard-0007.parquet`. A worker writes a `.part` file and renames it when done.
3. Columns: `puzzle_id`, `split`, `rating`, the 53 features, 10 `rule_<theme>` flags and 10 `label_<theme>` flags from the Lichess themes.
4. A rerun skips shards that exist. A crash loses one shard per worker.
5. `progress.json` holds counts, times and time left after each shard. It never holds a puzzle row.
6. `manifest.json` follows when every shard exists: input sha256, commits, rows per split and run time. One MLflow run logs in the `theme-features` experiment.

E2b trains only on `FEATURE_COLUMNS`, optionally plus the `rule_` flags. Puzzle id, split, rating and labels are metadata. The product never knows a puzzle rating.

Options:

- `--limit N` keeps the first N puzzles of each shard and writes to `theme-v1-sample/`. Laptop runs always use it.
- `--workers N` sets the worker processes. Use at most 2 on the laptop.
- `--puzzles`, `--out-dir`, `--commit`, `--expect-sha256` and `--no-mlflow` serve the Kaggle run.

Safety rules in the code:

- `job.lock` holds the PID of the running job. A second run stops while that process lives.
- A resume stops when finished shards come from another commit, or `ml/src` has uncommitted changes. `--allow-commit-change` overrides it, and the manifest lists both commits.
- A resume stops when `progress.json` has another features version or limit.

The full run is about 6.2 million puzzles. Features cost 0.70 ms and rules 0.29 ms per puzzle on the laptop. It runs on Kaggle, never on the laptop (CLAUDE.md, dev machine limits). The test split shards are read only by E2b's final score.

## Run a job on Kaggle

Long jobs run on Kaggle CPU, not the laptop. `premove_ml.kaggle_run` drives the `kaggle` CLI. It never reads the token.

Setup, once:

1. Install the CLI: `uv tool install "kaggle>=1.8.0"`. Check it with `kaggle --version`.
2. Create a new-style API token on kaggle.com. Save it as `.kaggle/access_token.txt` in your user folder.
3. Set `KAGGLE_USERNAME` to your Kaggle user name, or pass `--user` to every command.

Commands, from the repo root:

```
uv run --package premove-ml python -m premove_ml.kaggle_run data
uv run --package premove-ml python -m premove_ml.kaggle_run push
uv run --package premove-ml python -m premove_ml.kaggle_run status
uv run --package premove-ml python -m premove_ml.kaggle_run fetch
```

1. `data` uploads `ml/data/puzzles/puzzles.parquet` and its manifest once, as the private dataset `premove-puzzles-v1`. E2b then scores the same data as E1.
2. `push` stops if `ml/src` has uncommitted changes. It builds the `premove-ml` wheel and writes `job.json` with the commit, the source sha256 and the arguments. Then it uploads both as a new version of the private dataset `premove-ml-code` and starts the kernel `premove-theme-features`.
3. The kernel installs the wheel without mlflow, then runs `theme_features --workers 4 --no-mlflow` with `--commit` and `--expect-sha256`. Shards go to `/kaggle/working/features/`.
4. `status` prints the kernel status. The kernel log on kaggle.com shows the progress lines.
5. `fetch` downloads the output and moves new shards under `ml/data/features/`. Shards on the laptop stay. When the manifest arrived, it logs the MLflow run on the laptop.

`push --limit 200` runs a Kaggle sample first. It writes to `theme-v1-sample/`.

A Kaggle session ends after 12 hours. To continue a cut run: `fetch` keeps the finished shards. Attach them as input to a second push, and the job skips them. This step is not built, because the full run needs well under 12 hours.

### The dump job

`--job dump` runs `premove_ml.dump_extract` in the private kernel `premove-dump-extract`. The default `--job theme` runs the feature job as above.

```
uv run --package premove-ml python -m premove_ml.kaggle_run push --job dump --limit 200000 --shard-games 50000
uv run --package premove-ml python -m premove_ml.kaggle_run push --job dump
uv run --package premove-ml python -m premove_ml.kaggle_run status --job dump
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job dump
```

1. The kernel attaches only the code dataset. It streams the dump from Lichess with internet on.
2. It runs with 3 workers, because the reader needs the fourth core. It passes `--month 2026-10` and `--stop-after-s 39600`, so the job stops cleanly after 11 hours and Kaggle keeps the output.
3. `--limit` becomes `--limit-games`. A sample uses the same `--limit` and `--shard-games` as the laptop slice, so the shard counts compare one to one.
4. When the kernel is complete, `status` downloads only `progress.json`. `status` and `fetch` print "stopped early, N of about M shards" when the job stopped on its time limit. Such a run is not complete.
5. `fetch` moves new shards under `ml/data/dumps/` and logs each manifest in the `dump-extract` MLflow experiment.

### The human-optimal job (H4)

`--job human` runs `premove_ml.human_optimal` in the private kernel `premove-human-optimal`. The card is `model-cards/human-optimal.md`.

```
uv run --package premove-ml python -m premove_ml.human_optimal --build --dump-dir <positions-v2 month> --attempts-dir <attempts-v1 month>
uv run --package premove-ml python -m premove_ml.kaggle_run data --job human
uv run --package premove-ml python -m premove_ml.kaggle_run push --job human
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job human
```

1. `--build` writes three small files to `ml/data/human/inputs-v1/`: mistakes, puzzles and H0 attempts. It prints counts only.
2. `data --job human` uploads them as the private dataset `premove-human-optimal-v1`.
3. The kernel installs Stockfish with apt and maia2 with `--no-deps`. maia2 0.11.0 declares Python below 3.13, and Kaggle runs 3.13. maia2 downloads its weights from Google Drive and checks their sha256.
4. `fetch` places `report.json`, row files and the manifest under `ml/data/human/`. It logs the `human-optimal` MLflow run.

A laptop check needs no maia2: `--limit 5 --fake-maia --engine <repo>/node_modules/stockfish/bin/stockfish-19-lite-single.js --nodes 20000`.

### The eval traces job (H5)

`--job traces` runs `premove_ml.eval_traces` in the private kernel `premove-eval-traces`. The card is `model-cards/eval-traces.md`.

```
uv run --package premove-ml python -m premove_ml.eval_traces --build --dump-dir <positions-v2 month>
uv run --package premove-ml python -m premove_ml.kaggle_run data --job traces
uv run --package premove-ml python -m premove_ml.kaggle_run push --job traces
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job traces
```

1. `--build` writes `ml/data/traces/inputs-v1/h5-positions.parquet`: mistakes and controls per band. It prints counts only.
2. The kernel builds Stockfish 11 and 15 from the official tags under `/tmp`. The GPL binaries never reach the kernel output, the laptop or the repo.
3. The run has no laptop mode. It needs `--build-dir`, which only the Kaggle job passes.

### The sibling embeddings job (H6)

`--job siblings` runs `premove_ml.sibling_embeddings` in the private kernel `premove-sibling-embeddings`. The card is `model-cards/sibling-embeddings.md`.

```
uv run --package premove-ml python -m premove_ml.sibling_embeddings --build --table <puzzle_table.parquet>
uv run --package premove-ml python -m premove_ml.kaggle_run data --job siblings
uv run --package premove-ml python -m premove_ml.kaggle_run push --job siblings
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job siblings
uv run --package premove-ml python -m premove_ml.sibling_embeddings --score ml/data/siblings/sibling-embeddings-v1 --reads <board read JSON>
```

1. `--build` writes `ml/data/siblings/inputs-v1/h6-puzzles.parquet`: 20,000 catalog puzzles in md5 order.
2. The kernel installs maia2 with `--no-deps`, and loads ChessLM from the Hugging Face Hub. No vectors leave Kaggle.
3. `--score` adds the board-read P@10 and the verdict to `report.json`.

### The plan views job (c20)

`--job plans` runs `premove_ml.plan_views` in the private kernel `premove-plan-views`. It gives the engine's view of what the mover wants next, for the plan chain test.

```
uv run --package premove-ml python -m premove_ml.plan_views --build
uv run --package premove-ml python -m premove_ml.kaggle_run data --job plans
uv run --package premove-ml python -m premove_ml.kaggle_run push --job plans --limit 20
uv run --package premove-ml python -m premove_ml.kaggle_run push --job plans
uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job plans
```

1. `--build` reads `ml/data/study-fresh/rows.jsonl`. It keeps pool-half authors only: moves with `steps`, and 250 unlabelled moves. It writes `ml/data/plan-views/inputs-v1/c20-pool-steps.jsonl` and prints counts.
2. The kernel installs Stockfish with apt and runs 4 workers, one engine thread each, at 60,000 nodes per line.
3. The laptop's draft views used the product's engine build. Kaggle uses Debian's Stockfish, so compare pool runs with each other, not with the draft views.
4. `fetch` places `views.jsonl` and the manifest under `ml/data/plan-views/` and logs the `plan-views` MLflow run.

The player types study runs three jobs in order. Each job reads the output of the one before it on Kaggle, so nothing uploads from the laptop. Results: `model-cards/player-types.md`.

```
uv run --package premove-ml python -m premove_ml.kaggle_run push --job players
uv run --package premove-ml python -m premove_ml.kaggle_run push --job types
uv run --package premove-ml python -m premove_ml.kaggle_run push --job placing
```

## Train the theme models

```
uv run --package premove-ml python -m premove_ml.theme_lgbm train
uv run --package premove-ml python -m premove_ml.theme_lgbm score --split validation
```

`train` reads the feature shards in `ml/data/features/theme-v1/`. It fits one LightGBM model per pattern theme on a fixed 2,000,000-row train sample. It picks a threshold per theme on validation and writes `ml/data/models/theme-lgbm-v1/`. It then scores validation and logs one run in the `theme-lgbm` MLflow experiment. About 7 minutes on the laptop.

`score --split test` refuses to run without `--final`. Read the test split once, for the model card. The steps and the hand-labeled check are in `experiments/theme-lgbm/README.md`.

## Extract positions from a game dump

```
uv run --package premove-ml python -m premove_ml.dump_extract --month 2026-10 --limit-games 200000 --shard-games 50000 --workers 1
```

The job streams one Lichess monthly dump over HTTP and never stores it. E5 (think time) and E6 (blunder risk) read its output.

1. The reader downloads and decompresses the `.pgn.zst` in chunks and splits it into games.
2. Shard rule v1: shard k holds raw games k\*G to (k+1)\*G-1 of the file, in file order. G is `--shard-games`, 1,000,000 by default.
3. The reader checks the header lines of each game. Kept games of one shard go to a worker. The worker parses them with python-chess and writes `ml/data/dumps/positions-v1/<month>/shard-0007.parquet`.
4. A rerun reads the file again from the start. It only counts the games of finished shards and parses nothing there.
5. `progress.json` holds counts, bytes read and time left. It never holds a game. `manifest.json` follows when the whole file is read: sha256, counts by filter, rows per split, commits and run time.

Filters, in order. The manifest counts each one:

- `speed`: rapid or classical only. Lichess estimates base + 40 x increment seconds. Rapid is 480 to 1499 s, classical 1500 s or more.
- `rating`: both players rated 1600 or more.
- `bot`: no BOT player.
- `no_eval`: the game has no `%eval`. These games pass the first three filters but nobody had them analysed. The count measures a selection bias: analysed games lean toward games players wanted to review.
- `no_clock`: the game has no `%clk`.
- Parse skips: a move without `%clk`, a move without `%eval` (the last move of a mate or stalemate may lack it), illegal moves.

Columns, one row per ply, for the position before the move:

- `game_id`, `split` (split rule v1 on the game id), `ply` (1 based), `speed`, `base_s`, `inc_s`.
- `fen_before`, `uci`, `mover` (`w` or `b`), `mover_elo`, `opp_elo`.
- `clock_before_s`, `clock_after_s`, `opp_clock_s`, `think_s`. Think time is clock before minus clock after plus the increment. Each side's first move gets no increment. Negative values become 0, and the manifest counts them.
- `eval_before_cp`, `eval_before_mate`, `eval_after_cp`, `eval_after_mate`, from White's view. Ply 1 has no eval before.
- `pieces` (non-pawn, non-king pieces) and `phase`.
- `result`, `termination`. All terminations are kept.

Phase rule v1: endgame with 6 or fewer pieces, middlegame from ply 20 or with 10 or fewer pieces, else opening. The product takes phase from the Lichess game division. Dumps have no division, so this rule is our approximation.

Options:

- `--limit-games N` reads only the first N raw games and writes to `<month>-sample/`.
- `--stop-after-s S` starts no new shard after S seconds. `progress.json` then shows `stopped_early: true`, and no manifest is written. A rerun continues.
- `--source` reads another URL or a local `.pgn.zst`. Tests use it.
- `--commit`, `--expect-sha256` and `--no-mlflow` serve the Kaggle run. A full run from Lichess checks the sha256 against Lichess `sha256sums.txt`.

Safety rules in the code: the same `job.lock` and commit checks as the theme job. A resume also stops when the source size or `Last-Modified` differs, because shards follow the file's game order. A dropped download reopens at the byte it reached with an HTTP `Range` request.

The laptop slice above (October 2026, 200,000 raw games) kept 2,394 games and wrote 170,481 rows in 63 s. The full month is about 95 million games. It runs on Kaggle.

## Expected think time

```
uv run --package premove-ml python -m premove_ml.think_lines --month 2026-10 --limit 1000
uv run --package premove-ml python -m premove_ml.think_time train
```

`think_lines` runs the product line search (10,000 nodes, MultiPV 2) on a fixed sample of dump positions. It writes shards to `ml/data/think/lines-v1/<month>/`. A rerun skips finished shards. The manifest records the engine file sha256 and the `stockfish` npm version.

`think_time train` fits the eval-gap heuristic and a LightGBM model on log1p seconds. It writes `ml/data/models/think-lgbm-v1/` and logs one run in the `think-time` MLflow experiment. `score --split test` refuses to run without `--final`. The steps are in `experiments/think-time/README.md`.

## Blunder risk

```
uv run --package premove-ml python -m premove_ml.blunder_labels --month 2026-10
uv run --package premove-ml python -m premove_ml.blunder_risk train
```

`blunder_labels` labels the line search sample with the product blunder rule (a drop of 15 win-chance points). It joins the Lichess evals from the dump shards. It writes `ml/data/blunder/labels-v1/<month>/`.

`blunder_risk train` fits two logistic baselines (rating, rating plus clock) and two LightGBM models (with and without the clock). It writes `ml/data/models/blunder-lgbm-v1/` and logs one run in the `blunder-risk` MLflow experiment. `score --split test` refuses to run without `--final`. The steps are in `experiments/blunder-risk/README.md`.

## Export the served models

```
uv run --package premove-ml python -m premove_ml.onnx_export export
uv run --package premove-ml python -m premove_ml.hand_check score
```

`onnx_export` converts the served boosters to ONNX: 6 theme models, blunder risk without the clock and think time. hangingPiece and the 3 definitional themes come from the rules (`THEME_SOURCES`). It checks each file against LightGBM on 10,000 validation rows and times it with one thread. It writes `ml/data/models/onnx-v1/` with a `manifest.json` and logs one run in the `ml-serving` MLflow experiment. Train the three models first. ADR 0014 says where the files run.

`hand_check score` prints a third column, `served`, for the combination.

## Coach eval

```
uv run --package premove-ml python -m premove_ml.coach_eval pairs --split validation
uv run --package premove-ml python -m premove_ml.coach_eval run --split validation --limit 5 --dry-run
uv run --package premove-ml python -m premove_ml.coach_eval models
uv run --package premove-ml python -m premove_ml.coach_eval run --split test
uv run --package premove-ml python -m premove_ml.coach_eval score --split test
uv run --package premove-ml python -m premove_ml.coach_eval audit --split test
uv run --package premove-ml python -m premove_ml.coach_eval audit-score --split test
```

The coach eval measures the share of incorrect claims in move explanations. It compares a raw LLM with the engine-grounded pipeline. It copies the ACT-Eval method on our own CC0 positions.
The facts, the grounded prompt and the claim check live in `premove_chess` (`coach_facts.py`, `coach_check.py`). The API can then run the same code.

- `pairs` picks the fixed pairs: puzzle positions from the puzzle split and dump positions from the blunder labels. Validation has 10 and test has 100. It needs the puzzle Parquet, the line search sample and the blunder labels.
- `run --dry-run` uses a fake LLM and the real engine. It needs no key.
- A live run needs the four `COACH_EVAL_*` variables in `.env` (see `.env.example`). `models` lists the model ids the key can use.
- Every LLM answer is cached in `ml/data/coach-eval/cache/`. A rerun after a free tier limit costs no repeated calls. `--max-calls` caps live calls per run.
- `score` prints the four arms and logs one run in the `coach-eval` MLflow experiment.
- `audit` writes two blind CSV files for a hand check of the judge. `audit-score` reads them and prints the noise test.

The card is `model-cards/coach-eval.md`.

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
