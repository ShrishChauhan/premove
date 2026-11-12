# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-12
- Task: Session E5 (expected think time), plan plans/start-session-e5-from-witty-quokka.md
- Branches: feat/think-time (PR #58), feat/think-time-model (PR #59, base #58)
- Status: done. CI green on both PRs.

## Done
- `think_lines.py`: product line search (10,000 nodes, MultiPV 2, lite WASM in Node) on a md5 sample from ply 3.
- `features.position_features`: public wrapper over `_position`. Theme features v1 unchanged.
- Full run: 200,000 / 25,000 / 50,000 rows in `ml/data/think/lines-v1/2026-10/`. 40.3 ms per search, 5,818 s, commit e684853.
- Manifest: stockfish npm 19.0.1, engine sha256 ccb130d7...c91a. MLflow 9e56b51328194885b64caa7fc10498eb.
- `think_time.py`: `fit_heuristic`, `predict_heuristic`, `train_model`, `report`, CLI `train` and `score --final`.
- Test MAE log1p s: LightGBM 0.616, eval-gap heuristic 0.786, budget only 0.803. Median abs error 3.1, 3.8, 3.5 s.
- Model in `ml/data/models/think-lgbm-v1/`. MLflow ef31d63e368a45db9c042359f5ab6336.
- Card `ml/model-cards/think-time.md`. `ml/experiments/think-time/README.md`. ml README, phase line, glossary.

## In progress (exact stopping point)
- None. PRs #58 and #59 wait for Cowork review.

## Decisions made
- All 5 plan decisions as recommended. Review changes 1 to 5 applied.
- Shrish ran the full line search in his own PowerShell window (review change 2).

## Open problems / failing tests
- No failing tests.
- Critical positions get a smaller budget share (0.33) than normal (0.40). Cowork: time score from model only?
- Middlegame median seconds: LightGBM 4.9 s vs heuristic 4.8 s.
- PR #58 (989 lines with plan) and #59 (724) pass the 400 guide.
- Issues this session: see docs/process/issues-log.md (2026-11-12, Session E5 lines).

## Tests
- `uv run pytest ml/tests -q`: 208 passed. ruff, mypy clean. CI green on #58 and #59.

## Next step (first thing the next session does)
1. Cowork reviews #58, then #59. Shrish merges #58 first, then retargets #59 to main.
2. Then E6 (blunder risk) on the dump shards. The line search sample can give it features.
