# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-12
- Task: Session E2b (LightGBM theme models), plan plans/start-session-e2b-from-mighty-thunder.md
- Branches: feat/theme-lgbm (PR #55), feat/theme-lgbm-train (PR #56, base #55), feat/theme-lgbm-check (PR #57, base #56)
- Status: done. CI green on all three PRs.

## Done
- Rules v2: `themes.py` uses `premove_chess.hanging_pieces`. Same tp/fp/fn as v1 on validation and test.
- `kaggle_run.py` ships both wheels (`WHEEL_PACKAGES`). `premove_chess/py.typed` added.
- `theme_lgbm.py`: `train`, `score` (`--final` for test), `ThemeModels`, `load_split` (DuckDB 512 MB cap).
- Models in `ml/data/models/theme-lgbm-v1/`. 2M train rows, 438 s. MLflow 5d3dd245215448d2a4865a98e2e4d326.
- Test macro F1, 7 pattern themes: LightGBM 0.872, rules 0.719. E3 does not run (6 of 7 themes at 0.80 or more).
- `hand_check.py` and `ml/experiments/theme-lgbm/hand-labels.csv`: 100 rows, Shrish changed 2 (81, 99).
- Hand check: macro F1 (supported themes) rules 0.58, LightGBM 0.57. Fires on `none`: 0.12 and 0.07.
- Card `ml/model-cards/theme-classifier.md` done for E2. Phase doc line added.

## In progress (exact stopping point)
- None. PRs #55, #56, #57 wait for Cowork review.

## Decisions made
- All 5 plan decisions as recommended. Review changes 1 to 5 applied.

## Open problems / failing tests
- No failing tests.
- PR #56 (711 lines) and #57 (683) pass the 400 guide. Tests are about half. Issues log.
- Puzzle gain does not carry over to user positions. Pick the served method in E8 with this in mind.
- pin used all 500 rounds. More rounds or train rows may help.
- Issues this session: see docs/process/issues-log.md (2026-11-12 lines).

## Tests
- `uv run pytest ml/tests -q`: 186 passed. chess-core-py: 156 passed. ruff, mypy clean. CI green on #55 to #57.

## Next step (first thing the next session does)
1. Cowork reviews #55, then #56, then #57. Shrish merges in that order.
2. Then E5 (think time) on the dump shards, with DuckDB or Polars lazy scans.
