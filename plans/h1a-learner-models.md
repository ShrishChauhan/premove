# Plan: H1a, learner models on implicit attempts

- Status: done 2026-12-09. Gate missed on AUC, recorded in the card.
- Session: H1a (Phase H). H1 split: H1a builds the found-rate models, H1b replays repeats for FSRS.
- Branch: `feat/learner-models`
- Date: 2026-12-09

## Goal
- Row H1: on H0 data, compare a rating-only logistic, single-concept Elo and multi-concept Elo. Forgetting curves for 2 themes. Card gate: AUC 0.72 or more and calibration error under 5 points in the 60 to 95% band, or a recorded miss.
- The player model predicts whether a user solves an item. The session planner needs it for the 85% success target.

## Data
- Implicit attempts v1, 2026-10 (fit) and 2026-11 (test). 118,661 attempts. Time split, not a random one.

## Models (`ml/src/premove_ml/learner_models.py`, new)
1. Rating-only: logistic on mover rating and theme, fit on October with `blunder_risk.fit_logistic`.
2. Single-concept Elo: one skill per player, started from the rating model's logit. Each theme has a difficulty from the same fit. After each attempt the skill moves by K / (1 + a n) times the error (the uncertainty rule from Pelánek's Elo for education).
3. Multi-concept Elo: the same global skill plus one offset per player and theme, each with its own K.
- Elo runs in time order over both months. Its predictions before each update score the November attempts. K values come from a small grid scored on October.
4. Forgetting curves: found rate by days since the player's last attempt of the same theme (under 1, 1 to 3, 3 to 7, 7 to 14, 14 or more), for fork and hangingPiece.

## Metrics
- AUC (`blunder_risk.auc`), log loss, calibration error: the attempt-weighted mean gap between predicted and found rate, in points, over 5-point bins from 60 to 95%.

## Steps (tests first, synthetic players with known skill)
1. `ml/tests/test_learner_models.py`: calibration error is 0 for calibrated data. Elo beats rating-only when true skill differs from rating. Multi-concept beats single when skill differs by theme. Forgetting bins count right.
2. The module and a CLI that writes `ml/data/learner/learner-models-v1.json` and logs one MLflow run.
3. Card `ml/model-cards/learner-models.md`. Docs, PR, merge.

## Size
- About 280 lines plus tests.

## Dependencies
- None. numpy and duckdb only.

## Self-review (docs/process/review-checklist.md)
1. Scope: H1 models part. Pass. 2. Fixed decisions: pass. 3. Dependencies: none. Pass.
4. License: CC0 data. Pass. 5. Security: hashed ids only. Pass. 6. Tests first. Pass.
7. Done means: the gate or a recorded miss. Pass. 8. Size: under 400. Pass.
9. No product change. Pass. 10. Plain language. Pass. 11. Docs. Pass.
