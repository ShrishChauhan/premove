# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-22
- Task: Phase E wrap-up, plan plans/phase-e-wrap-up-from-jazzy-kazoo-of-2737cd0a-b2ac-4930-ac30-7635b41811fa.md
- Branch: feat/phase-e-wrap-up (draft PR #66)
- Status: in progress. Steps 1 to 3 and 7 to 12 done. Steps 4 to 6 (exit test 2) not run.

## Done
- Exit test 1 passes. Table in `docs/product/phase-e-decisions.md`, "Exit check". All Reproduce `--help` exit 0.
- Card fixes: `theme-classifier.md` run ids and manifest path, `dump-positions.md` manifest path.
- `ml/README.md`: Data snapshot note, Visual C++ runtime note, layout rows (decision 2 A).
- ARCHITECTURE `ml/` and worker rows, ml-plan Sequence status, 27 Phase E issues closed or carried, carried list, Vale fixes (143, 150).

## In progress (exact stopping point)
- Stopped before plan step 4. Free RAM was 0.9 GB, under the 3 GB review bar.
- Roadmap Phase E "done" marker held back until exit test 2 passes.

## Decisions made
- Both plan decisions A. PR opened as draft because exit test 2 is open.

## Open problems / failing tests
- Laptop: `C:\Windows\System32\msvcp140.dll` is 14.13 (2019). LightGBM and onnxruntime crash natively.
- Failing on laptop (access violation in lightgbm/basic.py): test_theme_lgbm.py (5 tests), test_think_time.py::test_model_beats_a_constant_and_is_deterministic, test_think_time.py::test_main_trains_scores_and_guards_test, test_blunder_risk.py::test_model_beats_the_base_rate_and_is_deterministic, test_blunder_risk.py::test_main_trains_scores_and_guards_test.
- test_onnx_export.py segfaults at collection.
- Issues this session: docs/process/issues-log.md, 2026-11-22 Session E wrap-up lines.

## Follow-ups
1. Shrish repairs the Microsoft Visual C++ Redistributable x64 (admin), then reruns `uv run pytest ml/tests -q`.
2. Close apps to free 3 GB RAM. Check `docker info` fails.

## Tests
- `uv run pytest ml/tests -q --ignore=ml/tests/test_onnx_export.py`: 301 passed, 9 failed (DLL, not code). No code changed.
- `uvx pre-commit run --all-files`: passes.

## Next step (first thing the next session does)
1. After the DLL repair and with 3 GB free: plan steps 4 to 6 on feat/phase-e-wrap-up. Record the result in "Exit test 2".
2. Then mark Phase E done in `docs/product/roadmap.md`, mark PR #66 ready.
