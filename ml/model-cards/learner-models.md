# Model card: learner models v1 (H1a)

## Purpose
Predict whether a player finds a tactic. The session planner needs this for the 85% success target. These models train on real games before any user exists.

## Data
- Implicit attempts v1 (`implicit-attempts.md`), 2026-10 and 2026-11. 118,661 attempts from 7,510 players. CC0.
- Time split: October fits the rating model and picks K. November (58,416 attempts, 73.3% found) is the test set.
- Report: `ml/data/learner/learner-models-v1.json`. Code: `premove_ml.learner_models`.

## Models
- Rating-only: logistic on rating and theme.
- Single-concept Elo: one skill per player on top of the rating model. Step K / (1 + 0.05 n). K 0.2.
- Multi-concept Elo: plus one offset per player and theme. K 0.2 and 0.1.
- Elo predicts each attempt before its update, in time order over both months.

## Results (November)

| Model | AUC | Log loss | Calibration error, 60 to 95% (points) | Gate |
|---|---|---|---|---|
| Rating-only | 0.647 | 0.554 | 0.7 | miss |
| Single-concept Elo | 0.655 | 0.551 | 0.4 | miss |
| Multi-concept Elo | 0.654 | 0.552 | 0.5 | miss |

- Gate (AUC 0.72 or more, calibration error under 5 points): missed on AUC. Calibration passes with room to spare.
- Elo adds 0.008 AUC over rating. Per-theme offsets add nothing: about 16 attempts per player in two months are too few to learn them.

Forgetting curves: found rate by days since the player's last attempt of the same theme.

| Days | under 1 | 1 to 3 | 3 to 7 | 7 to 14 | 14 or more |
|---|---|---|---|---|---|
| fork | 61.4% | 62.2% | 60.6% | 61.3% | 61.4% |
| hangingPiece | 79.2% | 80.3% | 81.4% | 80.5% | 82.3% |

- No decay. Implicit attempts are not practice: nothing is learned between them, so nothing is forgotten.

## What this means for the product
- The models know the player but not the position. All three use the same theme difficulty for every position. Item difficulty is the missing term. Puzzles carry a rating, and H4 tests a Maia-2 success prior per position.
- Calibration is good. A planner that targets 85% can trust these probabilities, even though they rank positions poorly.
- Start with single-concept Elo. It is the simplest model with a gain. Revisit per-theme offsets once users train for weeks.
- Forgetting needs real reviews. H1b replays repeats for FSRS, and real users will give true review data.

## Limits
- Tag precision limits carry over from the attempts card, especially for pin.
- October-only and November-only players differ: the months sample players separately.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.learner_models
```
