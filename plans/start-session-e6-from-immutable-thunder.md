# Plan: Session E6, blunder risk

- Status: in progress
- Session: E6
- Task: Blunder-risk model. Baselines: rating only, rating plus clock (logistic). Model: LightGBM. Metric: AUC and log loss.
- Branch: `feat/blunder-risk` (part 1), `feat/blunder-risk-model` (part 2, based on part 1)
- Date: 2026-11-12

## Context
- Row E6 of `docs/product/phase-e-decisions.md`. Done means: model card shows the model vs both baselines.
- `docs/product/ml-plan.md` section 3: the probability that a player at rating R blunders in a position, given the clock. The product uses it to pick training positions where the user is likely to go wrong.
- E5 is merged (#58, #59). Its line search sample (200,000 / 25,000 / 50,000 rows in `ml/data/think/lines-v1/2026-10/`) already holds product-engine features for dump positions. HANDOFF suggests reusing it.
- Base rate: the label job found 5.98% train, 5.86% validation, 6.10% test (11,964, 1,466 and 3,052 positives). The 3.0% planning estimate compared `mover` with "white", but the dump stores "w" and "b".
- No Docker. Data is read only through DuckDB (512 MB cap) and pyarrow column reads of the small sample. Never the 85M rows into RAM.


## Review changes applied (2026-11-12)
1. Fourth method `lightgbm_noclock`: the same LightGBM without `clock_before_s`, `opp_clock_s`, `base_s`, `inc_s`, `budget_s` and `clock_share`. Part 2, step 10. The card names the variant the session generator uses, and why.
2. Paired bootstrap on test: 1,000 resamples, seed 0, AUC difference of each method against `rating_clock`, 95% interval. "Beats" only when the interval excludes 0. `paired_bootstrap_auc` lands in part 1 with a known-answer test.
3. Lift = top-10% blunder rate / base rate, in every report row next to the top-10% rate.
4. The label scan spills under `ml/data/blunder/tmp-spill/` (E: drive). `blunder_labels` passes it to its own connect helper, which asserts the folder sits under `DATA_DIR`.

## Goal
- Label each line-search sample position: did the mover blunder? The label uses the Lichess evals from the dump and `premove_chess` rules.
- Fit three methods on train, tune on validation, score test once with `--final`:
  - `rating`: logistic regression on the mover's rating.
  - `rating_clock`: logistic regression on rating, log clock left and clock share of the move budget.
  - `lightgbm`: binary LightGBM on the E5 feature set (clock, ratings, phase, line search, board features).
- Report AUC, log loss and calibration by phase, clock bucket, rating band and speed. Write the model card.

## Label rule (chess logic, tests first)
- Blunder means `mover_drop(fen_before, eval_before, eval_after) >= BLUNDER_DROP` (15 win-chance points). Same rule as `premove_chess.move_tags.error_class`, so the product and the model agree.
- Evals come from the dump columns `eval_before_cp/_mate` and `eval_after_cp/_mate` (White's view).
- The final move of a mate or stalemate has no `eval_after` (141,931 rows in the month). The rule plays `uci` on `fen_before` with python-chess:
  - checkmate: eval after is `Mate(0)` with the opponent to move. The drop is negative, so no blunder.
  - stalemate: eval after is `Cp(0)`. A winning side that stalemates counts as a blunder.
- A row without `eval_before` is an error. The sample starts at ply 3, so it should never happen.

## Steps (in order, with file paths)

### Part 1: `feat/blunder-risk` (labels and logistic baselines, about 400 lines)
1. Check free RAM (`Get-CimInstance Win32_OperatingSystem`). Create `feat/blunder-risk` from main.
2. Tests first: `ml/tests/test_blunder_labels.py` (cases under Tests). Run, see them fail.
3. `ml/src/premove_ml/blunder_labels.py`:
   - `move_drop(fen_before, uci, before_cp, before_mate, after_cp, after_mate) -> float`. Reuses `premove_chess.Cp`, `Mate`, `mover_drop`, `BLUNDER_DROP`.
   - `label(dump_dir, lines_dir, out_dir) -> dict`. One DuckDB query per split (512 MB cap, 2 threads, spill folder, as `think_lines._connect`). It reads `game_id, ply, fen_before` from `lines_dir/<split>` with a row number. It joins the dump shards on `(game_id, ply)` for `uci` and the four eval columns. It keeps the lines shard order.
   - Writes `ml/data/blunder/labels-v1/2026-10/<split>.parquet` with `game_id, ply, drop, blunder`. Writes `manifest.json`: rows and positives per split, missing joins (must be 0), commit, dump manifest sha256, lines manifest sha256. No position in any printed output.
   - CLI: `python -m premove_ml.blunder_labels --month 2026-10`. Exit 1 when the lines or dump folder is missing.
4. Tests first: logistic and metric cases in `ml/tests/test_blunder_risk.py`.
5. `ml/src/premove_ml/blunder_risk.py`, first half:
   - `fit_logistic(x, y, l2=1e-4) -> (weights, bias)`: Newton steps (IRLS) in numpy, on standardized columns. Deterministic. About 25 lines.
   - `predict_logistic`, `auc` (rank-based, ties averaged), `log_loss` (clipped at 1e-7).
   - `baseline_columns(data, kind)`: `rating` = `mover_elo`. `rating_clock` = `mover_elo`, `log1p(clock_before_s)`, `log1p(clock_share)`.
6. Run part 1 on the real data, then scope check:
   ```
   uv run --package premove-ml python -m premove_ml.blunder_labels --month 2026-10
   ```
   Expect 275,000 labelled rows, 0 missing joins, a train blunder rate near 3%. Expected time: a few minutes (one streaming scan of 85M rows, 6 columns).
7. `uv run pytest ml/tests -q --tb=short`, `uv run ruff check ml`, `uv run ruff format --check ml`, `uv run mypy ml/src`. Commit. Push. Open PR. CI green.

### Part 2: `feat/blunder-risk-model` (LightGBM, report, card, docs)
8. Create `feat/blunder-risk-model` from `feat/blunder-risk`.
9. Tests first for the loader, report and CLI (cases under Tests).
10. `blunder_risk.py`, second half:
    - `load_split(lines_dir, labels_dir, split)`: reuses `think_time.load_split` for the feature matrix. Reads `game_id, ply` from the lines shards and checks they equal the label file keys row by row. Raises on any mismatch.
    - Features: `think_time.FEATURE_COLUMNS` unchanged. So Lichess evals, `think_s`, `uci`, `clock_after_s`, `result`, `termination` stay out, as in E5 (review change 1 there). A guard test checks it.
    - `params(threads)`: objective `binary`, metric `binary_logloss`, num_leaves 31, learning rate 0.05, min_data_in_leaf 200, seed 0, deterministic. No class weights, so the probabilities stay calibrated.
    - `train_model`: early stopping (100 rounds) on validation log loss, max 2000 rounds.
    - `report(preds, data)`: per method: rows, base rate, mean prediction, AUC, log loss, blunder rate in the top 10% of predictions. Groups: phase, clock bucket (`think_time.clock_bucket`), rating band (1600-1799, 1800-1999, 2000-2199, 2200+), speed. Each group row: rows, actual rate, mean prediction, AUC, log loss.
    - CLI `train` (fits all three, writes `ml/data/models/blunder-lgbm-v1/` with `model.txt`, `logistic.json`, `info.json`, scores validation, logs MLflow experiment `blunder-risk`) and `score --split test --final`. Exit 2 for test without `--final`. Exit 1 when shards or labels are missing.
11. Run on the real data (laptop, 2 threads, under a minute expected):
    ```
    uv run --package premove-ml python -m premove_ml.blunder_risk train
    uv run --package premove-ml python -m premove_ml.blunder_risk score --split test --final
    ```
12. Docs step (list below). Then tests, ruff, mypy. Commit. Push. Open PR against `feat/blunder-risk`. CI green.
13. Run /handoff on `feat/blunder-risk-model`.

## Files to create or change
- Create `ml/src/premove_ml/blunder_labels.py`, `ml/src/premove_ml/blunder_risk.py`.
- Create `ml/tests/test_blunder_labels.py`, `ml/tests/test_blunder_risk.py`. Reuse the synthetic lines builder pattern from `ml/tests/test_think_time.py` (`synthetic_table`, `write_lines`). Import it rather than copy, if the import stays clean.
- Create `ml/model-cards/blunder-risk.md` (from `ml/model-cards/TEMPLATE.md`), `ml/experiments/blunder-risk/README.md`.
- Change `ml/README.md` (blunder-risk section), `docs/product/phase-e-decisions.md` (E6 done line), `docs/reference/glossary.md` (Blunder risk), `HANDOFF.md`, `docs/process/session-log.md`, `docs/process/issues-log.md` if issues come up.
- Reused, unchanged: `premove_chess.mover_drop`, `BLUNDER_DROP`, `Cp`, `Mate`; `think_time.load_split`, `FEATURE_COLUMNS`, `CATEGORIES`, `clock_bucket`; `think_lines._connect` pattern; `tracking.start_run`.

## Tests (written first for chess logic)
`test_blunder_labels.py`:
- White drops from +50 cp to -400 cp: blunder. Same for Black, mirrored.
- A drop of exactly 15 points is a blunder. Just under 15 is not.
- Mate in 3 to +0 cp for the mover: blunder.
- A mover already lost (-900 cp to -1000 cp): small drop, no blunder.
- Final move gives checkmate, no eval after: no blunder.
- Final move stalemates while +800 cp: blunder. Stalemate while -800 cp: no blunder.
- Missing eval before: raises.
- `label` on a tiny fixture (3 dump games as Parquet, 2 line shards per split): keeps lines order, counts positives, writes the manifest, exit 1 on a missing folder, raises on a missing join.

`test_blunder_risk.py`:
- `fit_logistic` recovers known weights (within 0.1) on 20,000 seeded synthetic rows.
- `auc`: 1.0 for perfect order, 0.0 for reversed, 0.5 for all ties, matches a hand count on 6 rows.
- `log_loss` matches a hand value. Clipping keeps it finite at 0 and 1.
- `FEATURE_COLUMNS` holds no eval, `think_s`, `uci`, `clock_after_s`, `result` or `termination`.
- `load_split` raises when label keys and lines keys differ.
- `report` group rows sum to the split rows.
- LightGBM on synthetic data beats the constant base rate on log loss and gives the same model twice.
- `main`: train then score validation works on fixtures. Test split without `--final` returns 2.

## Done means (each check has a command and its expected result)
- `uv run pytest ml/tests -q --tb=short`: all pass (208 before, plus the new tests).
- `uv run ruff check ml` and `uv run ruff format --check ml`: clean. `uv run mypy ml/src`: no errors.
- `ml/data/blunder/labels-v1/2026-10/manifest.json`: 200,000 / 25,000 / 50,000 rows, 0 missing joins.
- `score --split test --final` prints AUC and log loss for `rating`, `rating_clock` and `lightgbm` on 50,000 test rows. The card copies them with the MLflow run ids.
- CI green on both PRs. /handoff replies "Ready for merge review."

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Module docstrings with run commands, as in `think_time.py`.
- `ml/model-cards/blunder-risk.md`: task, data (sample, label rule, positives), baselines, model, test results, calibration tables, limits, reproduce.
- Card limits: selection bias of analysed games (dump card), Lichess eval depth vs our 10,000 node features, players in both splits, one month, 1,500 test positives so AUC moves about 0.01.
- `ml/experiments/blunder-risk/README.md`: steps in order.
- `ml/README.md`, glossary entry "Blunder risk", E6 done line in `phase-e-decisions.md`.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Which positions to train on.
   - A (recommended): the E5 line search sample, 275,000 positions. It has the product engine's features (best line win chance, gap to second line, criticality). No new long job.
   - B: extend the line search sample. The md5 order makes a larger N a superset, but 1M more rows costs about 11 hours of laptop engine time.
   - C: a larger dump sample without engine features (2M rows, board and clock only). More positives, but it drops the features the product can compute and that likely matter most.
   - Why A: 1,500 test positives give AUC within about 0.01. That is enough to rank the three methods. B stays open if the gaps are small.
2. Label threshold.
   - A (recommended): blunder only, drop of 15 points or more. Same as the product's `error_class`.
   - B: mistake or worse, 10 points. 60% more positives, but it no longer matches the name.
3. Logistic regression library.
   - A (recommended): numpy Newton steps, about 25 lines with tests. No new dependency.
   - B: add scikit-learn. Standard, but a new dependency for 2 small models.
4. Lichess eval before the move as a feature.
   - A (recommended): leave it out, as E5 did. The product computes its own eval, and `best_win` from the line search already carries it.
   - B: add it. It may lift AUC a little, but only analysed games carry it.
5. Two PRs as in E5: labels and baselines first, then model and card. Recommended, because the full change is about 800 lines.

## Risks and things out of scope
- The label scan reads all 96 dump shards once. DuckDB stays at 512 MB. If it spills hard, run one split per query (already the plan) and check free RAM first.
- Lichess evals come from deeper searches than our 10,000 node features. The model learns Lichess's view of a blunder from a shallower engine view. The card says so.
- Analysed games lean toward sharp games and losses. Blunder rates and calibration inherit that bias.
- Out of scope: Maia-2 features (ml-plan says only if they help, on Kaggle), per-user personalisation, a player split, serving (E8), product use in session building.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. New data folders `ml/data/blunder/` and `ml/data/models/blunder-lgbm-v1/` sit under the gitignored `ml/data/`.

## Review (Cowork, 2026-11-12)

Verdict: approved with changes. Reusing the E5 sample is the right call: the features are the ones the product can compute, and no new long job is needed. The label rule reuses `mover_drop` and `BLUNDER_DROP`, so the model and the product agree on what a blunder is.

### Required changes
1. A no-clock variant. `ml-plan.md` says the product uses this model to pick training positions. A puzzle or a past position in a session has no game clock. Train a fourth method, `lightgbm_noclock`: the same LightGBM without the clock columns (`clock_before_s`, `opp_clock_s`, clock share, clock bucket inputs, `base_s`, `inc_s` and the budget). Report it next to the others. The card states which variant the session generator should use and why. Cost: one more training run, about a minute.
2. Confidence on the gaps. 1,500 test positives make small AUC gaps uncertain. Add a paired bootstrap on the test split (1,000 resamples, seed 0) for the AUC difference of each method against `rating_clock`, and report the 95% interval in the card. A method "beats" another only when the interval excludes 0. Test the bootstrap on a tiny case with a known answer.
3. Product-facing number. Keep the top-10% blunder rate (already planned) and add the lift: top-10% rate divided by the base rate. "Positions the model flags are N times likelier to be blunders" is the number the session generator and an interviewer care about.
4. Spill location. DuckDB's spill folder for the label scan must sit under `ml/data/` (the E: drive), not the system temp. Assert it in the `_connect` reuse, or pass it explicitly.

### Decisions (all accepted as recommended)
1. A: the E5 line search sample.
2. A: blunder only, 15 points.
3. A: numpy Newton steps, no scikit-learn.
4. A: no Lichess eval feature.
5. Two PRs.

### Notes, no action
- No Docker this session.
- If LightGBM's gain over `rating_clock` is inside the bootstrap interval, say so plainly in the card. That is a real finding, not a failure.
