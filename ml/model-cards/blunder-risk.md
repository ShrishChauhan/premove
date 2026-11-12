# Model card: blunder risk

- Session: E6
- Date: 2026-11-12
- Status: final for E6 (E8 serves it, see Serving)

## Task

Predict the chance that a player rated 1600 or more blunders in a position. The session generator uses it to pick training positions where the user is likely to go wrong.

## Data

- Source and license: Lichess open database, October 2026, CC0. Positions from `ml/model-cards/dump-positions.md` (E4), input sha256 `043906ebfade1bfeb7c00087590fac505370936c028525e4722e2dbd4986ae86`.
- Sample: the E5 line search sample (`ml/model-cards/think-time.md`). Per split, the first N rows by md5(game_id:ply), from ply 3. Train 200,000, validation 25,000, test 50,000. Each row has the product line search: 10,000 nodes, MultiPV 2, the product's lite engine.
- Split: dump split v1 (md5 of the game id). Test rows come from test games only.
- Label: `premove_ml.blunder_labels`, labels v1. A move is a blunder when the mover loses 15 win-chance points or more (`BLUNDER_DROP`). This is the rule `premove_chess.error_class` applies in the product. The evals are the Lichess evals in the dump. The final move of a mate or stalemate has no eval after. The job plays that move: checkmate counts as a won position, stalemate as 0 cp.
- Label run: one DuckDB scan of the dump shards, 104 s, 0 missing joins. DuckDB spills only under `ml/data/`.

| Split | Rows | Blunders | Rate |
|---|---|---|---|
| Train | 200,000 | 11,964 | 5.98% |
| Validation | 25,000 | 1,466 | 5.86% |
| Test | 50,000 | 3,052 | 6.10% |

## Baseline

Two logistic regressions, fit by Newton steps in numpy on standardized columns:

- Rating: the mover's rating. The log odds fall by 0.18 per standard deviation of rating (196 points).
- Rating plus clock: the rating, log1p of the clock left and log1p of the clock over the move budget.

## Model

LightGBM, binary objective, 31 leaves, learning rate 0.05, at least 200 rows per leaf, seed 0, deterministic. No class weights, so the probabilities stay calibrated. Early stopping on validation log loss.

Two variants, with the E5 think-time feature set:

- `lightgbm`: all 50 features. Clock, ratings, phase, speed, pieces, line search (legal moves, criticality, gap, best-line win chance, last move a capture) and the 33 board features. Early stopping kept 317 rounds on validation.
- `lightgbm_noclock`: the same without any clock input (clock left, opponent clock, base, increment, budget, clock over budget). Early stopping kept 364 rounds on validation.

Left out on purpose: the played move, think time, the time after the move, the result, the termination and every Lichess eval. A test guards this list.

Top features by gain, both variants: best-line win chance, criticality, ply, gap, mover rating, material difference, legal moves.

## Metric

- AUC: how well the method ranks blunder positions above the rest. The generator picks positions by rank, so AUC is the headline.
- Log loss: how good the probabilities are.
- Top-10% rate and lift: the blunder rate among the 10% of positions a method rates riskiest, and that rate over the base rate.
- Paired bootstrap: 1,000 resamples of the test rows, seed 0. Each method's AUC minus the rating plus clock AUC, with a 95% interval. A method beats the baseline only when the interval excludes 0.

## Results on the test split

50,000 positions, 3,052 blunders (6.10%).

| Method | AUC | Log loss | Top 10% rate | Lift | AUC minus rating plus clock (95%) |
|---|---|---|---|---|---|
| Rating | 0.531 | 0.2295 | 6.3% | 1.03 | -0.009 (-0.015, -0.004) |
| Rating plus clock | 0.540 | 0.2292 | 6.8% | 1.11 | |
| LightGBM, no clock | **0.831** | **0.1852** | **24.6%** | **4.03** | +0.291 (+0.279, +0.302) |
| LightGBM | 0.830 | 0.1852 | 24.6% | 4.02 | +0.290 (+0.279, +0.301) |

Positions the model flags as its riskiest 10% are 4 times likelier to hold a blunder than an average position. The baselines barely rank: rating and clock alone say little about a single move.

Rating plus clock beats rating only, and its interval excludes 0. Both LightGBM variants beat rating plus clock by a wide margin. The two LightGBM variants tie: 0.8305 against 0.8303. The run computed no interval for that pair. A gap of 0.0002 is far inside the noise of the other intervals.

Validation gave the same picture. AUC was 0.833 for LightGBM, 0.832 without the clock, 0.552 for rating plus clock and 0.544 for rating alone.

By phase (AUC, mean predicted / actual rate):

| Phase | Rows | Rating plus clock | LightGBM, no clock | LightGBM |
|---|---|---|---|---|
| Opening | 12,091 | 0.610, 5.8% / 2.4% | 0.858, 2.3% / 2.4% | 0.853, 2.3% / 2.4% |
| Middlegame | 21,897 | 0.541, 5.9% / 8.6% | 0.782, 8.4% / 8.6% | 0.783, 8.4% / 8.6% |
| Endgame | 16,012 | 0.516, 6.2% / 5.5% | 0.845, 5.4% / 5.5% | 0.845, 5.4% / 5.5% |

By clock left:

| Clock left | Rows | Rating plus clock | LightGBM, no clock | LightGBM |
|---|---|---|---|---|
| Under 30 s | 1,190 | 0.531, 7.5% / 7.1% | 0.851, 4.9% / 7.1% | 0.859, 6.0% / 7.1% |
| 30 to 120 s | 2,922 | 0.512, 6.5% / 6.2% | 0.855, 5.7% / 6.2% | 0.858, 5.9% / 6.2% |
| Over 120 s | 45,888 | 0.542, 5.9% / 6.1% | 0.829, 6.0% / 6.1% | 0.827, 6.0% / 6.1% |

By mover rating:

| Rating | Rows | Rating plus clock | LightGBM, no clock | LightGBM |
|---|---|---|---|---|
| 1600 to 1799 | 19,356 | 0.512, 6.9% / 6.6% | 0.833, 6.7% / 6.6% | 0.833, 6.7% / 6.6% |
| 1800 to 1999 | 17,216 | 0.518, 5.9% / 6.4% | 0.824, 6.0% / 6.4% | 0.823, 6.0% / 6.4% |
| 2000 to 2199 | 9,462 | 0.560, 5.0% / 5.1% | 0.829, 5.2% / 5.1% | 0.829, 5.2% / 5.1% |
| 2200 and up | 3,966 | 0.586, 4.1% / 4.4% | 0.846, 3.9% / 4.4% | 0.851, 3.8% / 4.4% |

By speed: rapid (46,364 rows) AUC 0.829 for both LightGBM variants. Classical (3,636 rows) 0.847 without the clock and 0.845 with it.

By the mover's best-line win chance, from the line search (AUC, then top-10% lift within the band). No row lacks a win chance. Rescored from the saved models, with no retraining.

| Win chance | Rows | Blunder rate | Rating | Rating plus clock | LightGBM, no clock | LightGBM |
|---|---|---|---|---|---|---|
| 0 to 20% | 6,459 | 0.3% | 0.503, 1.58 | 0.455, 1.58 | 0.892, 6.84 | 0.872, 5.79 |
| 20 to 40% | 5,167 | 9.2% | 0.533, 1.05 | 0.539, 1.11 | 0.741, 2.97 | 0.737, 2.99 |
| 40 to 60% | 24,391 | 5.7% | 0.539, 1.02 | 0.563, 1.36 | 0.825, 4.07 | 0.824, 4.11 |
| 60 to 80% | 6,104 | 13.5% | 0.556, 1.12 | 0.567, 1.26 | 0.710, 2.55 | 0.714, 2.43 |
| 80 to 100% | 7,879 | 4.5% | 0.520, 1.07 | 0.527, 0.96 | 0.824, 4.32 | 0.828, 4.41 |

Within a band, the no-clock model keeps a row-weighted AUC of 0.81 against 0.83 overall. So the win-chance curve explains only about 0.02 of its AUC. For session picking, the model finds risky positions inside each band. The generator can pick positions at any eval and need not favour balanced ones.

The 0 to 20% band holds 19 blunders, so its AUC and lift are noisy.

## Which variant the session generator uses

`lightgbm_noclock`. A position replayed in a session has no game clock, so the generator cannot feed clock inputs. On the test split it ranks as well as the full model. The clock helps only calibration under time pressure. With under 30 s left, the actual rate is 7.1%. The no-clock model predicts 4.9% and the full model 6.0%. That matters for time-score coaching on real games, not for picking positions. The full model stays available for scoring past moves with their clock.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.blunder_labels --month 2026-10
uv run --package premove-ml python -m premove_ml.blunder_risk train
uv run --package premove-ml python -m premove_ml.blunder_risk score --split test --final
```

- Git commit: labels d0ffcb3. Model code 8c5d47d. The training run logged d0ffcb3 as HEAD, with the model code not yet committed. The code did not change before the commit.
- MLflow run id: b5e421925d564a1cb18953d02581583d (experiment `blunder-risk`, train and validation). The test report is `ml/data/eval/blunder-risk-test.json`.
- Steps: `ml/experiments/blunder-risk/README.md`.

## Serving (E8)

ADR 0014: the worker runs `lightgbm_noclock` with ONNX Runtime. A replayed position has no clock. The browser uploads the line search fields with the move facts. The worker adds the board features.

ONNX export, laptop, one thread, 10,000 validation rows, `onnx_export export`, MLflow run a4389af9feb643eab9dad709abbe09d0:

- Size: 835 KB as ONNX, 1,281 KB as LightGBM text.
- Load: 31 ms, the median of 5 warm loads.
- Largest difference from LightGBM: 4.1e-7.
- 10,000 rows: 0.15 s, 15 µs per position.

## Limits

- Most of the signal is the position, not the player. The best-line win chance tops the gain list. But the curve alone explains only about 0.02 of the AUC (see the win-chance table). The rest comes from the line search and board features: criticality, gap, material, legal moves. So the model learns which positions are sharp. That is what the generator needs, but it does not measure the player.
- Label and features use different engines. The label uses the Lichess evals, from deeper server analysis. The features use our 10,000 node search. The model learns Lichess's view of a blunder from a shallower view.
- Selection bias from the dump: only games someone had Lichess analyse. These lean toward sharp games and losses. Blunder rates and calibration inherit that bias.
- 3,052 test blunders. AUC intervals are about 0.01 wide on each side.
- One month, players rated 1600 or more, 93% rapid. Classical rests on 3,636 test rows.
- Players can appear in train and test, because the split is by game. A per-user model needs a player split.
- No Maia-2 features. `ml-plan.md` adds them only if they help, on Kaggle. No personalization from user history yet.
