# Model card: theme classifier

- Session: E1 (rules baseline). E2 adds LightGBM and the test split numbers
- Date: 2026-10-22
- Status: draft

## Task

Name the tactic themes in a position and its best line, for 10 Lichess themes. The product labels the position before a user's mistake with the engine's best line. The rules stay as the fallback.

Themes: mateIn1, mateIn2, backRankMate, doubleCheck, discoveredAttack, fork, pin, skewer, hangingPiece, trappedPiece. The task is multi-label. One puzzle can have several themes or none.

## Data

- Source and license: Lichess puzzle database, CC0. https://database.lichess.org/
- Data version: sha256 `76335bfa7d7c4a7f93c1366d81549e53951ebb79dd43d34904cab8f22d962f8d`, Last-Modified Fri, 02 Oct 2026 08:51:45 GMT
- Split: puzzle split v1 (md5 of PuzzleId). Train 4,925,976, validation 616,750, test 614,615
- Filters: none. Every validation puzzle counts, also those with none of the 10 themes
- Labels: the Lichess `Themes` field, kept to the 10 themes

## Baseline

Rule-based tagger `premove_ml.themes`, rules version v1. One small rule per theme, written from the theme descriptions on lichess.org/training/themes. Rules run on the position after the first puzzle move, with the solver to move. The rules were tuned on a fixed 20,000 puzzle validation sample before this run.

## Metric

Per-theme precision, recall and F1. Macro F1 weighs every theme the same. Micro F1 sums the counts, so common themes weigh more. F1 fits because the themes are rare: a tagger that says "no" everywhere gets high accuracy and F1 of 0.

## Features v1 (E2a)

`premove_ml.features`, features version v1. 53 integer columns for one position and its line. The position is the one after the first puzzle move, with the solver to move. "own" is the solver, "opp" the other side.

- Position, per side (`own_` and `opp_`): piece counts, attacked pieces, attacked pieces with no defender, hanging pieces, pinned pieces, attacked squares in the king zone, pawn shield, king escape squares, a weak back rank and pseudo-legal moves.
- Position, shared: material difference, non-pawn material of both sides, in check, legal checks and legal captures.
- First solver move: piece, captured value, check, number of checkers, promotion, castling, mate, enemy pieces it attacks, the valuable ones among them, targets of a discovered slider, whether the moved piece hangs, and the opp pins, hanging pieces and king escapes after the move.
- Line: solver moves, captures, checks, promotions, mate at the end and material gained.

Full run, Kaggle CPU, 4 workers, features v1, rules v1, commit d98e8633928165e0ec9e19e444f5b9d9f828d724: 6,157,341 puzzles (train 4,925,976, validation 616,750, test 614,615), 0 skipped, 4,677 s. Manifest `ml/data/features/theme-v1/manifest.json`. MLflow run 134ad985e47946e585f4bc216f3914bd (experiment `theme-features`).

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

## Results on the test split

| Method | Macro F1 | Micro F1 |
|---|---|---|
| Rules v1 | E2 | E2 |
| LightGBM | E2 | E2 |

The test split stays unread until E2 reports both rows.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.puzzles
uv run --package premove-ml python -m premove_ml.theme_eval --misses 20
```

- Git commit: d814d1a6540a53dbdd8c7fdb7b11b4325b5d57ee
- MLflow run id: 3b408239b6774f5aa2decafce323d992 (experiment `theme-rules`)

## Limits

- Lichess themes come from the Lichess puzzle generator. They describe the whole solution as that generator saw it. Some false positives are label noise, not rule errors.
- `pin` covers only pins to the king. Pins to the queen or rook count as misses, so recall is low.
- `hangingPiece` fires on any first capture of a hanging piece. Lichess uses the tag more narrowly, so precision is low.
- Mates longer than 2 moves are out of scope.
- The rules were tuned while looking at validation scores. The test split number in E2 is the honest one.
- Puzzles start after the opponent's mistake. The product labels the position before the user's mistake. E2 checks that gap on 100 hand-labeled positions.
- The features read short, forcing puzzle lines. The product passes an engine line, which can be long. Cut it to the same shape before calling `line_features`, for example solver moves until the line stops forcing, at most 4. E2b or E8 picks the rule.
