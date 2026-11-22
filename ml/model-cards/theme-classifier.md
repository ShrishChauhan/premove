# Model card: theme classifier

- Session: E1 (rules baseline), E2b (rules v2, LightGBM, test split numbers)
- Date: 2026-10-22, updated 2026-11-12
- Status: done for E2 (E3 skipped). E8 serves a combination (see Serving)

## Task

Name the tactic themes in a position and its best line, for 10 Lichess themes. The product labels the position before a user's mistake with the engine's best line. The rules stay as the fallback.

Themes: mateIn1, mateIn2, backRankMate, doubleCheck, discoveredAttack, fork, pin, skewer, hangingPiece, trappedPiece. The task is multi-label. One puzzle can have several themes or none.

## Data

- Source and license: Lichess puzzle database, CC0. https://database.lichess.org/
- Data version: sha256 `76335bfa7d7c4a7f93c1366d81549e53951ebb79dd43d34904cab8f22d962f8d`, Last-Modified Fri, 02 Oct 2026 08:51:45 GMT, from `ml/data/puzzles/manifest.json`
- Split: puzzle split v1 (md5 of PuzzleId). Train 4,925,976, validation 616,750, test 614,615
- Filters: none. Every validation puzzle counts, also those with none of the 10 themes
- Labels: the Lichess `Themes` field, kept to the 10 themes

## Baseline

Rule-based tagger `premove_ml.themes`, rules version v1. One small rule per theme, written from the theme descriptions on lichess.org/training/themes. Rules run on the position after the first puzzle move, with the solver to move. The rules were tuned on a fixed 20,000 puzzle validation sample before this run.

Rules v2 (E2b) take the hanging list from `premove_chess.hanging_pieces` instead of a local copy. The output equals v1: a full validation run gives the same tp, fp and fn for every theme (616,750 puzzles, 0 skipped, 331 s). MLflow run ab049a607f0b4590a6750b8b90bcb773. It logged commit ea97c34, the HEAD at log time. `themes.py` is the same there as in the rules v2 commit 10f1507.

## Metric

Per-theme precision, recall and F1. Macro F1 weighs every theme the same. Micro F1 sums the counts, so common themes weigh more. F1 fits because the themes are rare: a tagger that says "no" everywhere gets high accuracy and F1 of 0.

## Features v1 (E2a)

`premove_ml.features`, features version v1. 53 integer columns for one position and its line. The position is the one after the first puzzle move, with the solver to move. "own" is the solver, "opp" the other side.

- Position, per side (`own_` and `opp_`), pieces: piece counts, attacked pieces, attacked pieces with no defender, hanging pieces, pinned pieces.
- Position, per side, king and moves: attacked squares in the king zone, pawn shield, king escape squares, a weak back rank, pseudo-legal moves.
- Position, shared: material difference, non-pawn material of both sides, in check, legal checks and legal captures.
- First solver move: piece, captured value, check, number of checkers, promotion, castling and mate.
- First solver move, effects: enemy pieces it attacks and the valuable ones among them. Targets of a discovered slider. Whether the moved piece hangs. The opp pins, hanging pieces and king escapes after the move.
- Line: solver moves, captures, checks, promotions, mate at the end and material gained.

Full run: Kaggle CPU, 4 workers, features v1, rules v1, commit d98e8633928165e0ec9e19e444f5b9d9f828d724. It read 6,157,341 puzzles (train 4,925,976, validation 616,750, test 614,615), 0 skipped, in 4,677 s. Manifest `ml/data/features/theme-v1/manifest.json`. MLflow run 134ad985e47946e585f4bc216f3914bd (experiment `theme-features`).

Sample run, laptop, 2 workers, `--limit 500`: 60 shards, 30,000 puzzles, 0 skipped, 117 s. DuckDB scans of the puzzle file take most of it. Features alone cost 0.70 ms per puzzle, rules 0.29 ms.

E2b trains only on these 53 columns, optionally plus the 10 rule flags. Puzzle id, split, rating and labels are metadata. The product never knows a puzzle rating.

## Results on the validation split (rules v1)

| Theme | Support | Precision | Recall | F1 |
|---|---|---|---|---|
| mateIn1 | 90,676 | 0.99 | 1.00 | 1.00 |
| mateIn2 | 81,881 | 1.00 | 1.00 | 1.00 |
| backRankMate | 21,010 | 0.65 | 1.00 | 0.79 |
| doubleCheck | 3,217 | 1.00 | 1.00 | 1.00 |
| discoveredAttack | 31,176 | 0.65 | 0.96 | 0.78 |
| fork | 78,919 | 0.63 | 0.87 | 0.73 |
| pin | 36,726 | 0.51 | 0.39 | 0.44 |
| skewer | 13,500 | 0.74 | 0.97 | 0.84 |
| hangingPiece | 22,502 | 0.41 | 1.00 | 0.58 |
| trappedPiece | 6,687 | 0.86 | 0.88 | 0.87 |
| macro F1 | | | | 0.80 |
| micro F1 | | | | 0.82 |

616,750 puzzles, 0 skipped, 779 s on the 2-core laptop.

## LightGBM (E2b)

`premove_ml.theme_lgbm`, model version v1, LightGBM 4.7.0. One binary model per pattern theme: backRankMate, discoveredAttack, fork, pin, skewer, hangingPiece, trappedPiece. mateIn1, mateIn2 and doubleCheck get no model. They are true by definition and both methods take them from the rule flags.

- Inputs: the 53 features plus the 10 rule flags (63 columns). Puzzle id, split, rating and labels never enter. `move_piece` is categorical.
- Train data: a fixed sample of 2,000,000 train puzzles, the first by md5 of the puzzle id. The 8 GB laptop sets the size.
- Parameters: 63 leaves, learning rate 0.1, at least 100 rows per leaf, 2 threads, seed 0, deterministic.
- Rounds: at most 500. Training stops after 30 rounds without a better validation log loss.
- Threshold: per theme, the cut from 0.05 to 0.95 with the best validation F1.
- Rounds used and cuts:

  | Theme | Rounds | Cut |
  |---|---|---|
  | backRankMate | 96 | 0.51 |
  | discoveredAttack | 109 | 0.44 |
  | fork | 189 | 0.49 |
  | pin | 500 | 0.37 |
  | skewer | 84 | 0.51 |
  | hangingPiece | 81 | 0.45 |
  | trappedPiece | 73 | 0.37 |

  pin used every round, so more rounds may still help it.
- Run: laptop, 438 s for loading, 7 models and scoring. Commit 73a928c. MLflow run 5d3dd245215448d2a4865a98e2e4d326 (experiment `theme-lgbm`).

### Validation split

Validation picked the stopping round and the cut, so these numbers run slightly high. The test split numbers below are the honest ones.

| Theme | Support | Rules v2 F1 | LightGBM precision | LightGBM recall | LightGBM F1 |
|---|---|---|---|---|---|
| mateIn1 | 90,676 | 1.00 | 0.99 | 1.00 | 1.00 |
| mateIn2 | 81,881 | 1.00 | 1.00 | 1.00 | 1.00 |
| backRankMate | 21,010 | 0.79 | 0.94 | 0.93 | 0.93 |
| doubleCheck | 3,217 | 1.00 | 1.00 | 1.00 | 1.00 |
| discoveredAttack | 31,176 | 0.78 | 0.87 | 0.91 | 0.89 |
| fork | 78,919 | 0.73 | 0.93 | 0.92 | 0.93 |
| pin | 36,726 | 0.44 | 0.76 | 0.66 | 0.71 |
| skewer | 13,500 | 0.84 | 0.88 | 0.94 | 0.91 |
| hangingPiece | 22,502 | 0.58 | 0.81 | 0.88 | 0.84 |
| trappedPiece | 6,687 | 0.87 | 0.92 | 0.89 | 0.90 |
| macro F1, 7 pattern themes | | 0.719 | | | 0.873 |
| macro F1, 10 themes | | 0.803 | | | 0.910 |
| micro F1, 10 themes | | 0.820 | | | 0.931 |

The three definitional rows are the rule flags in both columns. The LightGBM column there shows the same counts.

## Results on the test split

Each method read the test split once, on 2026-11-12. 614,615 puzzles, 0 skipped.

| Method | Macro F1, 7 pattern themes | Macro F1, 10 themes | Micro F1, 10 themes |
|---|---|---|---|
| Rules v2 | 0.719 | 0.803 | 0.819 |
| LightGBM v1 | 0.872 | 0.910 | 0.930 |
| Served (E8) | 0.835 | 0.884 | 0.901 |

| Theme | Support | Rules v2 F1 | LightGBM precision | LightGBM recall | LightGBM F1 |
|---|---|---|---|---|---|
| backRankMate | 20,779 | 0.78 | 0.94 | 0.93 | 0.93 |
| discoveredAttack | 31,267 | 0.78 | 0.86 | 0.91 | 0.89 |
| fork | 78,803 | 0.73 | 0.93 | 0.92 | 0.92 |
| pin | 36,973 | 0.45 | 0.77 | 0.66 | 0.71 |
| skewer | 13,602 | 0.84 | 0.89 | 0.94 | 0.91 |
| hangingPiece | 22,164 | 0.58 | 0.81 | 0.88 | 0.84 |
| trappedPiece | 6,774 | 0.87 | 0.92 | 0.89 | 0.90 |

The served row takes no new test read. Per-theme counts do not depend on each other. So it combines the logged test counts: LightGBM for 6 themes, and the rules (F1 0.58) for hangingPiece.

mateIn1, mateIn2 and doubleCheck score 1.00, 1.00 and 1.00 in every row. Both methods take them from the rules.

- Rules v2: `theme_eval --split test`, 313 s, commit 0c8be9b, MLflow run 8aa38d9ce01042328c4bc522383c2054. The counts equal the rules v1 flags in the test shards, a second parity check.
- LightGBM: `theme_lgbm score --split test --final`, models from the validation run above.

E3 call (Phase E decision 4): E3 does not run. LightGBM reaches F1 0.80 on 6 of the 7 pattern themes on the test split. Only pin misses, at 0.71.

## Hand-labeled check on user positions

100 positions before a blunder of the fixture user `thibault`, with the Lichess best line cut to 4 user moves. Sheet and method: `ml/experiments/theme-lgbm/`. Claude Code drafted the labels before any method ran. Shrish checked every row and changed 2 of 100 (rows 81 and 99, both to `none`), so the drafts count as reliable.

86 rows are `none`. Positives: fork 7, hangingPiece 4, pin 2, discoveredAttack 1. backRankMate, skewer and trappedPiece have no positive row. No row is a mate.

| Theme | Support | Rules v2 tp/fp/fn | LightGBM tp/fp/fn | Served tp/fp/fn |
|---|---|---|---|---|
| discoveredAttack | 1 | 1/5/0 | 1/1/0 | 1/1/0 |
| fork | 7 | 6/3/1 | 5/2/2 | 5/2/2 |
| pin | 2 | 1/2/1 | 1/3/1 | 1/3/1 |
| skewer | 0 | 0/1/0 | 0/1/0 | 0/1/0 |
| hangingPiece | 4 | 4/1/0 | 2/1/2 | 4/1/0 |

| Measure | Rules v2 | LightGBM | Served (E8) |
|---|---|---|---|
| Macro F1, the 4 themes with support | 0.58 | 0.57 | 0.65 |
| Micro F1 | 0.63 | 0.58 | 0.67 |
| Share of `none` rows where the method names a theme | 0.12 | 0.07 | 0.07 |

The served column is optimistic. E8 chose the combination after looking at these same 100 rows. A larger hand check confirms it or not: about 300 rows, some labeled without drafts.

- On real user positions the two methods tie. The puzzle gain does not carry over.
- LightGBM raises fewer false alarms on quiet positions: 6 of 86 against 10 of 86.
- LightGBM misses 2 of the 4 hanging pieces that the rules find.
- 14 positives give rough numbers. One row moves a theme F1 by a lot.

## Serving (E8)

ADR 0014: the worker runs the models with ONNX Runtime. `THEME_SOURCES` in `premove_ml.theme_lgbm` names the method per theme:

- LightGBM: backRankMate, discoveredAttack, fork, pin, skewer, trappedPiece.
- Rules: hangingPiece, mateIn1, mateIn2, doubleCheck. The rules are also the fallback when a model fails to load.

Why: on user positions LightGBM names a theme on fewer quiet rows (6 of 86 against 10 of 86). The rules find all 4 user hanging pieces, LightGBM 2.

ONNX export, laptop, one thread, 10,000 validation rows, `onnx_export export`, MLflow run a4389af9feb643eab9dad709abbe09d0:

| Model | ONNX size | LightGBM text | Load | Max difference | Flips at the cut |
|---|---|---|---|---|---|
| backRankMate | 443 KB | 675 KB | 15 ms | 1.8e-7 | 0 |
| discoveredAttack | 510 KB | 772 KB | 27 ms | 1.9e-7 | 0 |
| fork | 899 KB | 1,339 KB | 35 ms | 3.8e-7 | 0 |
| pin | 2,385 KB | 3,503 KB | 93 ms | 3.8e-7 | 0 |
| skewer | 387 KB | 593 KB | 15 ms | 2.1e-7 | 0 |
| trappedPiece | 338 KB | 517 KB | 14 ms | 1.8e-7 | 0 |

Load is the median of 5 warm loads. The 6 models score 10,000 rows in 0.44 s together, 44 µs per position. One position alone takes 0.02 to 0.05 ms per model.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.puzzles
uv run --package premove-ml python -m premove_ml.theme_eval --misses 20
uv run --package premove-ml python -m premove_ml.theme_lgbm train
uv run --package premove-ml python -m premove_ml.theme_eval --split test
uv run --package premove-ml python -m premove_ml.theme_lgbm score --split test --final
uv run --package premove-ml python -m premove_ml.hand_check score
```

`theme_lgbm` reads the E2a shards in `ml/data/features/theme-v1/`. See `ml/README.md` to rebuild them.

Runs behind the test split numbers:

- Rules v2: commit 0c8be9b, MLflow run 8aa38d9ce01042328c4bc522383c2054 (experiment `theme-rules`). Report `ml/data/eval/theme-rules-test.json`.
- LightGBM: models from commit 73a928c, MLflow run 5d3dd245215448d2a4865a98e2e4d326 (experiment `theme-lgbm`). `score` logs no MLflow run. Report `ml/data/eval/theme-lgbm-test.json`.
- Rules v1 on validation (E1): commit d814d1a6540a53dbdd8c7fdb7b11b4325b5d57ee, MLflow run 3b408239b6774f5aa2decafce323d992.

## Limits

- Lichess themes come from the Lichess puzzle generator. They describe the whole solution as that generator saw it. Some false positives are label noise, not rule errors.
- `pin` covers only pins to the king. Pins to the queen or rook count as misses, so recall is low.
- `hangingPiece` fires on any first capture of a hanging piece. Lichess uses the tag more narrowly, so precision is low.
- Mates longer than 2 moves are out of scope.
- The rules were tuned while looking at validation scores. The test split numbers are the honest ones.
- Training gap: every training puzzle has a tactic. LightGBM never saw a quiet position, yet 86 of 100 user positions have no theme. On those it still names a theme 7 times in 100.
- Puzzles start after the opponent's mistake. The product labels the position before the user's mistake. The hand check shows the puzzle gain does not carry over to those positions.
- The hand check covers one player and only blunders, from fast games.
- User lines are cut to 4 user moves, the same shape as puzzle lines (E2b decision 3).
- LightGBM trained on 2,000,000 of 4,925,976 train puzzles. pin used all 500 rounds and may gain from more data or rounds.
