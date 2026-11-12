# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-12
- Task: Session E8 (ML serving), plan plans/start-session-e8-from-keen-eclipse.md
- Branches: feat/ml-serving (PR #62, code), feat/ml-serving-docs (PR #63, docs, base #62)
- Status: done. CI green on both PRs.

## Done
- Phase E decision 3 accepted on Nov 12: free LLM tier first, about $5 only if too noisy.
- `ml` deps: onnx 1.23.2, onnxmltools 1.16.0, onnxruntime 1.31.1. Root mypy override for their missing hints.
- `premove_ml/onnx_export.py`: `export_booster`, `onnx_predict`, `parity`, `measure`, `rss_bytes`, `write_manifest`, CLI `export`.
- `theme_lgbm.THEME_SOURCES`, `served_tags`: LightGBM for 6 themes, rules for hangingPiece and 3 definitional themes.
- `hand_check score` adds a `served` column: macro F1 0.65, micro 0.67, 7 of 100 quiet rows (optimistic).
- Output `ml/data/models/onnx-v1/`: 8 ONNX files, 11.2 MB, load 0.43 s, 60 MB RSS. Max diff 7e-6, 0 flips.
- MLflow a4389af9feb643eab9dad709abbe09d0 (experiment `ml-serving`).
- ADR 0014 (worker serving, data path, upload fields, model-free report, cost). D3 row points to it.
- Serving sections in the three model cards. Served test row: macro F1 7 themes 0.835, no new test read.
- Cowork review changes 1 to 4 applied. All 4 decisions as recommended.

## In progress (exact stopping point)
- None. #62 and #63 wait for Cowork review.

## Decisions made
- Models run in the worker with ONNX Runtime. Blunder serves no-clock. Think time serves LightGBM.

## Open problems / failing tests
- No failing tests.
- Served theme mix chosen on the same 100 hand-check rows. A 300-row check would confirm it.
- Worker cost (1.7 s CPU per user per night) comes from laptop timings. Measure on the Oracle VM.
- `premove_ml.features` must move into a worker-installed package before integration.
- Issues this session: see docs/process/issues-log.md (2026-11-12, Session E8 lines).

## Tests
- `uv run pytest ml/tests -q`: 253 passed. ruff clean. `mypy ml/src ml/tests` and root `mypy` clean. CI green on #62 and #63.

## Next step (first thing the next session does)
1. Cowork reviews #62, then #63. Shrish merges #62 first, then retargets #63 to main.
2. Then E7 (coach eval, free tier first per decision 3).
