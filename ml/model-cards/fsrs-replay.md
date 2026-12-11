# Model card: FSRS replay v1 (H1b)

## Purpose
Test whether a spaced-repetition memory model predicts repeats better than fixed intervals. The session planner would use it to time reviews. This replay runs on real games before any user exists.

## Data
- Implicit attempts v1 (`implicit-attempts.md`), 2026-10 and 2026-11, loaded with `learner_models.load()`. CC0.
- A repeat is a later attempt by the same player on the same theme. It counts as a review of the earlier attempt. Found is a pass (Good), missed is a lapse (Again).
- 118,661 attempts give 100,077 reviews. October reviews fit. November has 51,710 reviews, 73.8% found.
- November gaps are short: median 1.06 days, and 48% fall on the same day.
- Report: `ml/data/learner/fsrs-replay-v1.json`. Code: `premove_ml.fsrs_replay`.

## Models
- FSRS-6 default: the published formulas and default weights, written by hand from the open-spaced-repetition wiki. Recall R = (1 + factor t / S) ^ -decay.
- FSRS-6 fit: a grid on 2 weights, a scale on the initial stabilities and the decay, by October log loss. Best: scale 0.01 and decay 0.02, both at the grid edge.
- Interval rate: one October found rate per gap bucket (under 1, 1 to 3, 3 to 7, 7 to 14, 14 or more days).
- Overall rate: the October review found rate.

## Results (November reviews)

| Model | AUC | Log loss | Calibration error, 60 to 95% (points) | Mean prediction |
|---|---|---|---|---|
| FSRS-6 default | 0.535 | 1.451 | 10.7 | 89.3% |
| FSRS-6 fit | 0.544 | 1.279 | 12.6 | 89.4% |
| Interval rate | 0.519 | 0.575 | 0.4 | 74.2% |
| Overall rate | 0.500 | 0.575 | 0.7 | 74.5% |

- FSRS ranks repeats a little better than the gap alone (0.544 against 0.519 AUC). Its pass and lapse history carries a weak skill signal.
- FSRS probabilities are far too high. It predicts 89% where players find 74%. Log loss is more than twice the baselines.
- Fitting 2 weights does not fix it. FSRS assumes recall near 100% right after a review. A missed tactic minutes later breaks that assumption.
- The interval rate barely beats the overall rate. H1a found the same: implicit attempts show no forgetting.

## What this means for the product
- This test was weak by design. Implicit attempts are not practice, so nothing is learned or forgotten between them. FSRS gains little here, as H1a predicted.
- Do not schedule reviews with FSRS default weights on found rates. Its recall is for memory of a known answer, not for finding a tactic in a new position.
- Keep the H1a Elo model for success odds. A review scheduler needs real review data from users who solve the same item again.
- Revisit FSRS once users repeat items over weeks. Fit all weights on that data, not on implicit attempts.

## Limits
- A theme is not an item. A repeat is a new position with the same motif, so "recall" means skill, not memory.
- Half the November reviews fall on the same day. FSRS treats them with its short-term rule only.
- The calibration error counts only predictions in the 60 to 95% band. Many FSRS predictions fall above it.
- The fit searches 2 of 21 weights on a coarse grid.

## Reproduce

```
uv run --package premove-ml python -m premove_ml.fsrs_replay
```
