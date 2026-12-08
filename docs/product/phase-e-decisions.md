# Phase E Decisions: ML Track

Written by Cowork on Oct 22, 2026, before C9. Scope: Phase E only. The models, metrics and order come from `docs/product/ml-plan.md`. This file turns that plan into sessions and lists the decisions each session needs.

## What Phase E delivers
- Four models or evaluations, each compared with a simple baseline on held-out data: mistake themes, expected think time, blunder risk and coach grounding.
- A model card for each one: data, baseline, metric, result, limits.
- One model in the product path: the theme classifier labels the position before a user's mistake. Rules stay as the fallback.
- Exit test 1: each model card shows the model and the baseline on the same frozen test split, with the command that reproduces the numbers.
- Exit test 2: a new developer reruns one experiment from `ml/README.md` alone.

## How Phase E runs with Phase D
- Phase E needs no design decisions, so it can run while C6b is paused.
- E1 gives Phase D its puzzle table (D4 needs it).
- Long jobs first (decided Oct 27). Some ML steps run for hours with no one watching: feature extraction, the dump extraction, CNN training. The sessions that build and launch those jobs come first. Phase D sessions run while the jobs work. The sessions that read the results come after.

### Order from Oct 27
1. E2a: build the theme feature job, test it on a sample, launch the full run.
2. E4: build the dump extraction job, test it on a small slice, launch it on Kaggle.
3. Phase D sessions (D2, D3) while both jobs run.
4. E2b: train and score LightGBM on the finished features. Fast.
5. E3 only if decision 4 calls for it. Then E5 and E6 on the E4 output, then E7 and E8.

### Rules for every long job
- Sharded output: the job writes numbered Parquet shards. A rerun skips shards that exist, so a crash or a Kaggle time limit loses one shard, not the run.
- Progress file: counts, elapsed time and time left, no data rows. Shrish or Claude Code can check it at any time.
- Manifest at the end: input sha256, code commit, row counts, run time. The model card cites it.
- A sample mode (`--limit`) runs the same code in minutes. CI and the session test use it. The full run is launched once, by hand.
- The test split is never read for tuning. Features for it are computed, but only E2b's final score reads them.

### Kaggle setup (Shrish, once, before E2a's launch)
- Create a Kaggle account and verify a phone number. Kaggle needs it for internet access and GPUs in notebooks.
- Create a new-style API token. Save it in `.kaggle/access_token.txt` in your user folder, outside the repo. It needs Kaggle CLI 1.8.0 or later. Claude Code never reads it, the same rule as `.env`.
- The `kaggle` CLI pushes a job (`kaggle kernels push`), checks it (`kaggle kernels status`) and downloads its output (`kaggle kernels output`). So a job runs on Kaggle without a browser open.

## Technical decisions

### Folder: a new `ml/` workspace member (recommended)
- `ml/` is a uv workspace member, like `api/` and `workers/`. Its own `pyproject.toml` holds the heavy libraries (polars, duckdb, lightgbm, scikit-learn, mlflow, onnx). The API image never installs them.
- Layout: `ml/src/premove_ml/` (code), `ml/experiments/` (one folder per experiment with a `run.py` and a short `README.md`), `ml/model-cards/`, `ml/notebooks/` (Kaggle only).
- `ml/data/` and `ml/mlruns/` are gitignored. Scripts download and rebuild all data. No data file enters git.
- The CI path rules gain an `ml` filter. CI runs lint and unit tests on small fixtures only, never training.

### Data handling
- The puzzle database is CC0 (6,157,341 puzzles on Oct 22). Fields: PuzzleId, FEN, Moves, Rating, RatingDeviation, Popularity, NbPlays, Themes, GameUrl, OpeningTags. The file also has DailyDate (Unix milliseconds, set on 1,787 rows), found in E0.
- Download once, stream-decompress the `.zst` file and write Parquet. Never keep the CSV.
- Game dumps are tens of GB. Stream-filter on Kaggle or the Oracle VM. Keep only filtered rows as Parquet.
- Split by a hash of PuzzleId (or game id): 80 train, 10 validation, 10 test. The test split is frozen in E1 and read only for the final number in each model card.
- Claude Code never prints or reads raw data rows into the session. It uses counts, schemas and summaries (project rule).

### Chess library for Python: python-chess (decision for Shrish)
- python-chess is GPL-3.0. chess-core uses chess.js to keep the web bundle free of GPL. Here the code runs on our laptop, Kaggle and our server. Nothing is shipped to users, so GPL has no effect on the web app.
- ADR 0002 already names python-chess. D0 (the Python tag port) uses the same library.
- The repo has no LICENSE file yet. Pick one before the repo goes public (Phase F).

### Tracking: MLflow on the laptop
- Local file store in `ml/mlruns/`. No server. Each run logs parameters, metrics, the data version and the git commit.
- The model card copies the final numbers. MLflow is the working log, the card is the record.

### Theme classifier scope
- Start with the 10 themes the coach uses. Six are tactics: fork, pin, skewer, hanging piece, discovered attack, trapped piece. Four are checks and mates: double check, back-rank mate, mate in 1, mate in 2. Use Lichess theme names.
- Risk: a puzzle starts after the opponent's mistake, while the product labels the position before the user's mistake. The theme of the best line is the label in both cases. E2 checks this on 100 hand-labeled positions from the fixture users.

### Coach evaluation cost (decision for Shrish)
- ACT-Eval needs LLM API calls. `ml-plan.md` estimates a few dollars. The project rule is free tiers only.
- Option A: use a free API tier (Gemini or another free model) for both arms. Free, slower, weaker models.
- Option B: spend about $5 once. Needs the spend gate. Better numbers for the portfolio.
- Cowork recommends A first, then B only if A results look too noisy to report.

## Session plan (Phase E)

| # | Branch | Task | Done means |
|---|---|---|---|
| E0 | feat/ml-setup | `ml/` workspace member, gitignored data, MLflow, model card template, `ml/README.md`. Script that downloads the puzzle DB, checks it and writes Parquet. Frozen split by PuzzleId hash. CI `ml` path rule | `uv run` rebuilds the Parquet. Row count matches the source. Split sizes logged. CI passes |
| E1 | feat/theme-rules | Rule-based theme tagger with python-chess for the 10 themes. Evaluation harness: per-theme precision, recall, F1 on the validation split. Puzzle table export (id, FEN, moves, rating, themes) for D4. Tests first | Each rule has fixture tests. Baseline F1 table in the model card draft |
| E2a | feat/theme-features | Hand-built features (material, attacked and defended pieces, king safety, checks, mobility, move type) as a sharded, resumable job over all three splits. Tests first on hand-built positions. Sample run, then launch the full run (decision 6) | Feature tests pass. Sample run time recorded. Full run launched, progress file updating |
| E2b | feat/theme-lgbm | LightGBM, one model per theme, on the E2a features. Report macro F1 on the 7 pattern themes as the headline (mateIn1, mateIn2 and doubleCheck are true by definition, rules already score 1.00). Switch `themes.py` to `premove_chess.board_tags` with a rules version bump. Check on 100 hand-labeled user positions | LightGBM vs rules on the test split in the model card. Hand-labeled check recorded |
| E3 | feat/theme-cnn | Kaggle notebook: board planes, small CNN, same split and metric. Optional (decision) | CNN vs LightGBM vs rules in the model card, or a dated note that E3 was skipped |
| E4 | feat/dump-extract | Streaming filter of one monthly dump: rapid and classical, both players rated 1600 or more, games with clocks and `%eval`. Parquet of positions with clock, eval, rating, phase. A sharded Kaggle job (decision 7). Session runs it on a small slice, then launches the full month | Slice run passes on the laptop. Kaggle job launched. Data card with counts and filters when it finishes |
| E5 | feat/think-time | Baseline: eval-gap heuristic (C5 criticality). Model: LightGBM on the features in `ml-plan.md`. Metric: MAE on log seconds, calibration by phase | Model card: model vs heuristic on the test split |
| E6 | feat/blunder-risk | Baselines: rating only, rating plus clock (logistic). Model: LightGBM. Metric: AUC and log loss | Model card: model vs both baselines |
| E7 | feat/coach-eval | ACT-Eval: raw LLM vs engine-grounded pipeline (engine facts, small LLM, claim check). Share of incorrect claims | Evaluation card with both arms and the cost spent |
| E8 | feat/ml-serving | ONNX export of the theme model. Size and speed check in the browser (onnxruntime-web) and on the server. Rules stay the fallback. Pick where it runs | ADR records the choice. Model loads in under 1 s on the phone, or runs on the server. All model cards complete |

E0 done on Oct 22: `ml/` member, puzzle Parquet with split rule v1, MLflow on SQLite, ADR 0013.

E1 done on Oct 22: theme rules v1 with python-chess, macro F1 0.80 on validation. Puzzle table for D4. Model card draft in `ml/model-cards/theme-classifier.md`.

E2a done on Nov 10: features v1 (53 columns), the sharded job and the Kaggle runner. Full run on Kaggle CPU with 4 workers: 6,157,341 puzzles, 0 skipped, 78 minutes, commit d98e863. Shards in `ml/data/features/theme-v1/`.

E4 done on Nov 11: October 2026 dump on Kaggle (kernel version 3, commit 38b8f46). 95,395,628 games, 1,184,986 kept, 84,843,646 positions, 7.3 h. Data card in `ml/model-cards/dump-positions.md`.

E2b done on Nov 12: rules v2 and LightGBM for the 7 pattern themes. Rules v2 use the shared `hanging_pieces`, with the same output as v1. On the test split, the macro F1 on those 7 is 0.872 for LightGBM and 0.719 for the rules. On 100 hand-labeled user positions the two tie. E3 call: E3 does not run, because LightGBM reaches F1 0.80 on 6 of the 7 themes. Card in `ml/model-cards/theme-classifier.md`.

E5 done on Nov 12: line search sample of 275,000 dump positions with the product engine in Node. Test MAE on log1p seconds: LightGBM 0.616, eval-gap heuristic 0.786, budget only 0.803. The heuristic is poorly calibrated by phase. LightGBM stays within 0.08 per phase. Card in `ml/model-cards/think-time.md`.

E6 done on Nov 12: blunder labels for the E5 sample, 6.1% blunders on test. Test AUC: LightGBM without the clock 0.831, with the clock 0.830, rating plus clock 0.540, rating 0.531. The riskiest 10% of positions hold 4 times the base blunder rate. The session generator uses the no-clock variant. Card in `ml/model-cards/blunder-risk.md`.

E8 done on Nov 12: the models run in the worker with ONNX Runtime (ADR 0014). Themes combine LightGBM for 6 pattern themes with the rules for hangingPiece and the 3 definitional themes. Blunder risk serves the no-clock model and think time serves LightGBM. 8 ONNX files, 11.2 MB, load in 0.43 s together and match LightGBM. The worker meets the 1 s load target. Not all model cards are complete yet: E7's coach eval card waits for E7.

E7 done on Nov 22: coach eval on 100 CC0 test pairs, Groq free tier, 0 dollars. Incorrect claims: raw LLM 57.2%, grounded pipeline 10.8%, template 9.5%. The gap of 39.6 to 53.3 points is a lower bound. The noise test failed 3 of 5 rules, mostly on engine depth and sentence-level audit marks. Shrish skipped the $5 paid judge run. Card in `ml/model-cards/coach-eval.md`.

Table rows keep their numbers. The run order is in "Order from Oct 27" above.

Each session follows the usual loop: plan, Cowork review, tests first, docs step, PR, Cowork diff review.

## Exit check (Nov 22)

### Exit test 1: model cards
Each check read the card and ran `--help` for every Reproduce subcommand. All `--help` calls exit 0.

| Card | Model | Baselines | Test split | Reproduce | Run id | Result |
|---|---|---|---|---|---|---|
| theme-classifier | LightGBM v1, served mix | Rules v2 | 614,615 puzzles, once on Nov 12 | 6 commands | Rules 8aa38d9c, LightGBM 5d3dd245, test reports | Pass after fix |
| think-time | LightGBM | Budget only, eval-gap heuristic | 50,000 positions | 3 commands | ef31d63e, test report | Pass |
| blunder-risk | LightGBM, with and without clock | Rating, rating plus clock | 50,000 positions | 3 commands | b5e42192, test report | Pass |
| coach-eval | Grounded pipeline, pre and post | Raw LLM, template | 100 pairs | 4 commands | e2aac0ca, commit 651c786 | Pass |
| dump-positions (data card) | None | None | Not applicable | 2 commands | 6789f705, kernel version 3 | Pass after fix |

Fixes, wording only:

- theme-classifier: the run id lines named the E1 validation run. They now name the runs and reports behind the test split numbers. The data line names `ml/data/puzzles/manifest.json`.
- dump-positions: the counts section now names its manifest path.

Finding outside the cards: native ML code crashes on this laptop. `onnx_export --help` segfaults at `import onnxruntime`. LightGBM training raises an access violation. The system `msvcp140.dll` is version 14.13 from 2019. The other runtime files are 14.52, installed Nov 20. Shrish repaired the Microsoft Visual C++ Redistributable, and `msvcp140.dll` is now 14.52. `pytest ml/tests` then gave 320 passed on the laptop.

### Exit test 2: rerun from the README
Claude Code ran this dry run, not a new developer. Each use of knowledge from outside `ml/README.md` counts as a README gap.

Status: pass. Run on Nov 22 in a fresh worktree of main (58b8e53), with the steps of `ml/README.md` from Install to "Score the theme rules". Cowork dropped the 3 GB free-RAM bar after the SSD swap. Docker was off.

- `uv sync`: 20 s from the uv cache.
- `premove_ml.puzzles`: download and build in 5 min 48 s, no memory error. DuckDB ran with its default cap.
- `theme_eval --limit 20000`: 21 s in the worktree, 19 s in the main checkout.

| Data | sha256 | Last-Modified | Rows | Validation |
|---|---|---|---|---|
| Main checkout, cited by the cards | `76335bfa7d7c` | Oct 2, 2026 | 6,157,341 | 616,750 |
| Fresh download | `7b0d235fa40c` | Nov 1, 2026 | 6,193,530 | 620,448 |

The fresh download is the November snapshot. Both runs score the same rules v2 on the first 20,000 validation puzzles by md5 of PuzzleId. Macro F1 is 0.81 and micro F1 0.82 in both. Every theme's precision, recall and F1 match to two decimals. Supports differ by 5 puzzles at most, for example hangingPiece 711 against 715.

The worktree and its data, about 1.3 GB with `.venv`, are deleted. `git worktree list` shows only the main checkout. The main checkout run overwrote the full validation report. Claude Code restored it from a copy.

Gaps found:

- The README did not say that a fresh download is a newer monthly snapshot. Added a "Data snapshot" note.
- The README did not say that LightGBM and onnxruntime need a current Microsoft Visual C++ Redistributable on Windows. A winget install can leave an old `msvcp140.dll` until a repair. Added to Install.
- The README did not say that a `--limit` run overwrites the full report in `ml/data/eval/`. Added to "Score the theme rules".

## Carried to later phases
Issue numbers are line numbers in `docs/process/issues-log.md` at this commit.

Phase D:

- 173, 177: facts engine depth for the D-phase coach. 10k nodes cause most grounded and template errors (E7 follow-up 1). G0 (2026-12-09): facts now run 100k nodes. Depth still causes most errors. G1 states a fact only when two depths agree.
- 178: claim types for reasoning sentences (E7 follow-up 2). G0 added reasoning facts. The v2 audit still found false reasons behind true claims. Carried to G1.
- 145: should the time score drop the criticality class and use the think-time model alone.
- 174: `coach_eval run` rewrites the results file with finished pairs only.
- New, no issue line: group audit rows by position in `coach_eval.write_audit` (E7 follow-up 3).

Phase F:

- 165: measure worker cost per user on the Oracle VM.
- 170: confirm Groq limits from response headers before any budget.

Later:

- 140: more rounds or the full train split for the pin model.
- 138, 160: a wider hand check of 300 rows from more users.
- 154: no-clock blunder risk under-predicts fast moves.
- 153: bootstrap interval between the two blunder LightGBM variants.
- 146: a seconds-scale objective for think time.
- 159: onnxmltools converts to opset 15 at most.
- 117: a plain `uv sync` installs every workspace member.
- 180: the judge missed claims, so the coach eval gap is a lower bound.

## Decisions for Shrish
1. Folder: a new `ml/` uv workspace member with gitignored data (recommended).
2. Python chess library: python-chess (GPL-3.0) for `ml/` and the Phase D port. Server and laptop only (recommended). Accepted on Oct 22.
3. Coach evaluation cost: free tier first, $5 only if needed (recommended), or $5 from the start. Accepted on Nov 12: free tier first, about $5 only if results are too noisy. On Nov 13 the provider moved from Gemini to Groq. The Gemini free tier allows 20 requests per model per day, and the run needs about 500.
4. E3 (CNN on Kaggle): keep it as optional (recommended), or always run it. Optional means: run it only if LightGBM misses F1 0.80 on most themes. Or run it for the deep-learning line on the resume.
5. Order: E0 and E1 first, then alternate with Phase D (recommended). Replaced on Oct 27 by "Order from Oct 27".
6. Where E2a's full run happens. Changed on Oct 28 to B: the laptop has a faulty system SSD and 8 GB RAM, and crashes under memory pressure. Long jobs run on Kaggle. Old option A: the laptop, overnight. The puzzle data is already there, and the run is a few hours. E1 scored 616,750 puzzles in 13 minutes, and features cost more per puzzle. Keep the laptop plugged in with sleep off. B: Kaggle CPU (now chosen). Upload the exact laptop puzzle Parquet once as a private Kaggle dataset, so E2b scores the same data as E1. The code goes up as a wheel. E2a builds this runner, and E4 reuses it.
7. Where E4 runs. A: Kaggle CPU (recommended). A monthly dump is tens of GB, too slow over a home connection, and Kaggle runs for up to 12 hours a session. Shards make the limit safe. B: the Oracle VM, once Phase F sets it up. Accepted on Oct 27.
8. E3 timing. A: decide after E2b, by decision 4 (recommended). The GPU quota is weekly and E3 may not be needed. B: launch E3 right after E2a, in parallel. Accepted on Oct 27.

## Risks
- A job left alone can fail at 2 a.m. Shards and the progress file make the loss small and visible.
- Kaggle GPU quota and the Oracle VM limits can change. Keep every step runnable on a small sample on the laptop.
- The laptop has 2 cores and probably 8 GB RAM. Use Polars lazy scans and DuckDB, never load the full puzzle file into pandas.
- Puzzle themes describe the solution, not the mistake. The hand-labeled check in E2 measures the gap.

## Sources
- Lichess open database (puzzles, evaluations, game dumps): https://database.lichess.org/
- python-chess license (GPL-3.0): https://github.com/niklasf/python-chess
- ACT-Eval: https://www.alphaxiv.org/abs/2608.04240
- Model plan and compute plan: `docs/product/ml-plan.md`
