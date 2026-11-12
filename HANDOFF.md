# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-12
- Task: Session E6 (blunder risk), plan plans/start-session-e6-from-immutable-thunder.md
- Branches: feat/blunder-risk (PR #60), feat/blunder-risk-model (PR #61, base #60)
- Status: done. CI green on both PRs.

## Done
- `blunder_labels.py`: `move_drop`, `is_blunder`, `connect` (spill only under ml/data), `label`, CLI.
- Labels in `ml/data/blunder/labels-v1/2026-10/`: blunders 5.98% / 5.86% / 6.10%, 0 missing joins, 104 s.
- `blunder_risk.py`: `fit_logistic` (numpy Newton), `auc`, `log_loss`, `top_rate`, `paired_bootstrap_auc`.
- Same file: `load_split` (key check), `train_model`, `report`, CLI `train` and `score --final`.
- Methods: rating, rating_clock, lightgbm_noclock, lightgbm. Models in `ml/data/models/blunder-lgbm-v1/`.
- Test AUC: 0.531, 0.540, 0.831, 0.830. Lift top 10%: 1.03, 1.11, 4.03, 4.02.
- Both LightGBM beat rating_clock: +0.29, 95% interval excludes 0. MLflow b5e421925d564a1cb18953d02581583d.
- Card `ml/model-cards/blunder-risk.md` (generator uses no-clock). Experiment README, ml README, glossary, E6 line.
- Cowork review changes 1 to 4 applied. All 5 decisions as recommended.

## In progress (exact stopping point)
- None. PRs #60 and #61 wait for Cowork review.

## Decisions made
- Session generator uses `lightgbm_noclock`. Replayed positions have no clock, and ranking ties.

## Open problems / failing tests
- No failing tests.
- Win-chance bands: within-band AUC 0.81 vs 0.83 overall. The curve explains about 0.02 of the AUC.
- No-clock model under-predicts under 30 s (4.9% vs 7.1%).
- Issues this session: see docs/process/issues-log.md (2026-11-12, Session E6 lines).

## Tests
- `uv run pytest ml/tests -q`: 240 passed. ruff clean. `mypy ml/src ml/tests` clean. CI green on #60 and #61.

## Next step (first thing the next session does)
1. Cowork reviews #60, then #61. Shrish merges #60 first, then retargets #61 to main.
2. Then E7 (coach eval, free tier first per decision 3).
