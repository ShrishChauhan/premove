# Plan: H1b, FSRS replay on implicit attempts

- Status: done 2026-12-11. Results in the card.
- Session: H1b (Phase H). Second half of row H1 after H1a (learner models).
- Branch: `feat/fsrs-replay`
- Date: 2026-12-11

## Goal
- Row H1: replay repeats as reviews and compare FSRS against fixed intervals.
- A repeat is a later attempt by the same player on the same theme. It counts as a review of the earlier attempt.
- The question: does a memory model predict a repeat better than the time since the last attempt alone?

## Data
- Implicit attempts v1 through `learner_models.load()`. 2026-10 fits, 2026-11 tests.
- The first attempt of each player and theme starts the memory. Only later attempts are reviews.

## Models (`ml/src/premove_ml/fsrs_replay.py`, new)
1. FSRS-6 by hand with the published default weights. Source: the open-spaced-repetition FSRS wiki.
   - Recall R = (1 + factor t / S) ^ -decay, with factor set so R is 0.9 at t = S.
   - Found maps to Good (3), missed maps to Again (1).
   - Initial stability and difficulty, difficulty update with linear damping and mean reversion.
   - Stability after recall and after a lapse. Same-day reviews use the short-term rule.
2. FSRS fit: a small grid on 2 weights (an initial stability scale and the decay), scored by October log loss.
3. Interval baseline: one found rate per elapsed-days bucket (under 1, 1 to 3, 3 to 7, 7 to 14, 14 or more), fit on October reviews.
4. Constant baseline: the October review found rate.

## Metrics
- AUC, log loss (`blunder_risk`), calibration error (`learner_models.calibration_error`), on November reviews.

## Steps (tests first, synthetic review sequences)
1. `ml/tests/test_fsrs_replay.py`: recall falls with elapsed time. Stability grows after a pass and drops after a lapse. Difficulty rises after a lapse. Replay marks only repeats as reviews. Baselines compute right.
2. The module and a CLI that writes `ml/data/learner/fsrs-replay-v1.json` and logs one MLflow run.
3. Card `ml/model-cards/fsrs-replay.md`. Docs, PR.

## Docs
- `ml/model-cards/fsrs-replay.md` (new), `docs/product/design-notes.md` (one line), `docs/process/session-log.md` (one line).

## Size
- About 220 lines of code plus tests.

## Dependencies
- None. numpy and duckdb only. FSRS is about 40 lines, so no `fsrs` package.

## Self-review (docs/process/review-checklist.md)
1. Scope: H1 replay part only. Pass. 2. Fixed decisions: pass. 3. Dependencies: none. Pass.
4. License: formulas only, no code copied. CC0 data. Pass. 5. Security: hashed ids only. Pass.
6. Tests first. Pass. 7. Done means: the four checks pass and the report exists. Pass.
8. Size: under 400. Pass. 9. No product change. Pass. 10. Plain language. Pass. 11. Docs step names each doc. Pass.
