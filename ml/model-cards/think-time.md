# Model card: expected think time

- Session: E5
- Date: 2026-11-12
- Status: final for E5 (E8 serves it, see Serving)

## Task

Predict how long a player rated 1600 or more spends on a position, given the clock. The product compares the actual time with this expected time. That gives a per-move time score: slow on obvious moves, rushed on critical ones.

## Data

- Source and license: Lichess open database, October 2026, CC0. Positions from `ml/model-cards/dump-positions.md` (E4), input sha256 `043906ebfade1bfeb7c00087590fac505370936c028525e4722e2dbd4986ae86`.
- The dump has only the Lichess eval of the played move, with no second-best line. So `premove_ml.think_lines` runs the product line search on a fixed sample: 10,000 nodes, MultiPV 2, cleared hash per position (ADR 0012).
- Engine: `stockfish-19-lite-single.js` from the `stockfish` npm package 19.0.1, the product's build, run in Node v24.18.0. File sha256 `ccb130d7ff29408531c47d859a49f91d59d4f482d05a53eb1a3231a4f624c91a`.
- Sample: per split, the first N rows by md5(game_id:ply), from ply 3. Train 200,000, validation 25,000, test 50,000.
- Split: dump split v1 (md5 of the game id), so the test rows come from test games only.
- Filters: plies 1 and 2 are left out. They are each side's first move, with no increment, so their think time is not real. Moves of 0 s stay in (premoves are real).
- Line search run: 40.3 ms per search, 5,818 s on 2 laptop workers, commit e684853. MLflow run 9e56b51328194885b64caa7fc10498eb (experiment `think-lines`).

Criticality classes in the test sample: flexible 29,725, normal 14,939, critical 2,924, obvious 1,974, forced 438.

## Baseline

Two baselines, both capped at the clock left. The move budget is (base + 40 x increment) / 40 seconds, as in `premove_chess.clock`.

- Budget only: every move gets the median share of the budget on train, 0.30.
- Eval-gap heuristic (C5 criticality): one median share per class, from the gap between the two best lines and `split_obvious`. On train: forced 0.13, obvious 0.13, critical 0.33, normal 0.40, flexible 0.28.

## Model

LightGBM, objective L1 on log1p seconds, 63 leaves, learning rate 0.05, seed 0, deterministic. Early stopping on validation stopped at round 1143. Predictions are capped at the clock left.

Features:

- Clock: clock left, opponent clock, base, increment, budget, clock over budget, ply.
- Players and game: both ratings, phase, speed, pieces.
- Line search: legal moves, criticality class, gap, the mover's win chance from the best line, last move a capture.
- Board: the 33 board features of E2a (`position_features`).

Left out on purpose: the played move, the time after it, the result, the termination and every Lichess eval. Lichess evals exist only for players who analyse their games, so the product cannot count on them. A test guards this list.

Top features by gain: clock over budget, ply, legal moves, last move a capture, clock left, pieces, best-line win chance, gap.

## Metric

Mean absolute error on log1p seconds. Think times are skewed: the median is 5 s and the mean 11.7 s. On the log scale, a 2 s miss on a 4 s move weighs like a 20 s miss on a 40 s move. The median absolute error in seconds is the readable number. Calibration: mean predicted against mean actual log1p seconds, by phase, speed and clock bucket.

## Results on the test split

50,000 positions. Lower is better.

| Method | MAE log1p s | Median abs error (s) | Mean pred | Mean actual |
|---|---|---|---|---|
| Budget only | 0.803 | 3.5 | 1.875 | 1.975 |
| Eval-gap heuristic | 0.786 | 3.8 | 1.889 | 1.975 |
| LightGBM | **0.616** | **3.1** | 1.930 | 1.975 |

LightGBM cuts the heuristic's log error by 22%. The heuristic beats budget only by 2%.

By phase (MAE log1p s / median abs error):

| Phase | Rows | Heuristic | LightGBM |
|---|---|---|---|
| Opening | 12,091 | 0.751 / 3.2 s | 0.550 / 1.6 s |
| Middlegame | 21,897 | 0.839 / 4.8 s | 0.668 / 4.9 s |
| Endgame | 16,012 | 0.740 / 3.2 s | 0.596 / 2.6 s |

By clock left (MAE log1p s / median abs error):

| Clock left | Rows | Heuristic | LightGBM |
|---|---|---|---|
| Under 30 s | 1,190 | 0.716 / 3.0 s | 0.431 / 1.1 s |
| 30 to 120 s | 2,922 | 0.707 / 3.2 s | 0.573 / 2.4 s |
| Over 120 s | 45,888 | 0.793 / 3.8 s | 0.624 / 3.3 s |

By speed: rapid (46,364 rows) 0.774 / 3.4 s for the heuristic and 0.608 / 3.0 s for LightGBM. Classical (3,636 rows) 0.944 / 10.0 s and 0.723 / 6.7 s.

Validation gave the same picture: LightGBM 0.617, heuristic 0.791, budget only 0.805.

What this means: 92% of moves have more than 2 minutes left. There the model's typical miss is about 3 seconds, and the heuristic's about 4 seconds. With under 30 s left, the model misses by about 1 s and the heuristic by about 3 s. The model reads the clock directly.

Calibration by phase, mean predicted against mean actual log1p seconds:

| Phase | Actual | Heuristic | LightGBM |
|---|---|---|---|
| Opening | 1.573 | 1.864 | 1.492 |
| Middlegame | 2.316 | 1.905 | 2.285 |
| Endgame | 1.814 | 1.886 | 1.774 |

The heuristic predicts nearly the same time in every phase. It is too slow in the opening and too fast in the middlegame. LightGBM stays within 0.08 of the actual mean in each phase. It sits a little low everywhere, because an L1 model predicts the median and the median is below the mean for skewed times.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.think_lines --month 2026-10 --workers 2
uv run --package premove-ml python -m premove_ml.think_time train
uv run --package premove-ml python -m premove_ml.think_time score --split test --final
```

- Git commit: line search e684853. Model code 7f622eb. The training run logged e684853 as HEAD, with the model code not yet committed. The code did not change before the commit.
- MLflow run id: ef31d63e368a45db9c042359f5ab6336 (experiment `think-time`, train and validation). The test report is `ml/data/eval/think-time-test.json`.
- Steps: `ml/experiments/think-time/README.md`.

## Serving (E8)

ADR 0014: the worker runs LightGBM with ONNX Runtime. The eval-gap heuristic stays as the fallback. The browser uploads the line search fields with the move facts. The worker adds the board features.

ONNX export, laptop, one thread, 10,000 validation rows, `onnx_export export`, MLflow run a4389af9feb643eab9dad709abbe09d0:

- Size: 5,414 KB as ONNX, 6,728 KB as LightGBM text.
- Load: 200 ms, the median of 5 warm loads.
- Largest difference from LightGBM: 6.9e-6 (log1p seconds).
- 10,000 rows: 0.41 s, 41 µs per position.

## Limits

- Critical positions get a smaller share of the budget (0.33) than normal ones (0.40). So "critical" from a 10,000 node search does not mean "players think longer". One likely reason: many critical positions have a forcing reply that players see fast. The heuristic class adds little on its own. The time score should use the model, not the class.
- In the middlegame, the median error in seconds is no better than the heuristic (4.9 s against 4.8 s). The model fits the log scale, so it trades a few long misses for many short ones.
- Selection bias from the dump: only games someone had Lichess analyse. These lean toward sharp games and losses.
- One month, players rated 1600 or more, 93% rapid. Classical rests on few rows, and blitz is not covered.
- Clocks have whole-second resolution. Moves under 1 s count as 0 s.
- Phase is the dump's phase rule v1, not the Lichess division the product uses.
- Players can appear in train and test, because the split is by game.
- The model says what a typical player does, not what is right. A fast move on a critical position can be correct.
- "Number of reasonable moves" from `ml-plan.md` needs more than MultiPV 2. The product runs MultiPV 2, so the model uses the gap and the class instead.
