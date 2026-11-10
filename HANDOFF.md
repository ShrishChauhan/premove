# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-10
- Task: Session E2a (theme features job), plan plans/start-session-e2a-from-modular-quill.md
- Branch: feat/theme-features (PR #48), feat/theme-features-job on it (PR #49), feat/kaggle-runner on that (PR #50)
- Status: built and tested. Kaggle launch not done: the kaggle CLI is not installed.

## Done
- #48: first commit holds the Oct 27 and Oct 28 doc changes from main. `ml/src/premove_ml/features.py` (`puzzle_features`, `line_features`, `FEATURE_COLUMNS`, 53 columns, `FEATURES_VERSION` v1).
- #49: `ml/src/premove_ml/theme_features.py` (`run`, `main`, `shard_of`, `SHARD_SQL`, `log_manifest`). Shards, `progress.json`, `manifest.json`, `job.lock`, commit check on resume. `pyarrow` direct dependency, mypy override.
- #50: `ml/src/premove_ml/kaggle_run.py` (`data`, `push`, `status`, `fetch`), `ml/kaggle/kernel.py`.
- Sample run on the laptop: `--limit 500`, 2 workers, 60 shards, 30,000 rows, 0 skipped, 117 s. Rerun skipped 60. One deleted shard redone alone.
- Timing on 20,000 validation puzzles: features 0.70 ms, rules 0.29 ms per puzzle.

## In progress (exact stopping point)
- Stopped before plan steps 15 and 16 (Kaggle upload and launch). Steps 1 to 14 done.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- Review changes 2 to 6 and the Oct 28 addendum applied. Decisions as recommended.
- Kaggle token is the new-style `~/.kaggle/access_token.txt`. Needs CLI 1.8.0 or later. Phase E doc updated.

## Files changed
- ml: `features.py`, `theme_features.py`, `kaggle_run.py`, `kaggle/kernel.py`, 3 test files, `pyproject.toml`, README, model card.
- Root: `pyproject.toml` (mypy pyarrow override), `uv.lock`, ARCHITECTURE, glossary, CLAUDE.md, phase-e decisions, design notes, issues log.

## Open problems / failing tests
- No failing tests. ml suite 99 passed. CI green on #48 and #49. #50 CI was running at handoff.
- Issues logged: Kaggle CLI missing, Kaggle Python version vs `requires-python`, PR 3 size 433 lines.

## Tests
- `uv run pytest ml/tests -q`: 99 passed in 210 s (61 earlier, 18 features, 12 job, 8 runner). mypy, ruff check, ruff format: clean.

## Next step (first thing the next session does)
1. Shrish: `uv tool install "kaggle>=1.8.0"`, then `kaggle --version`. Set `KAGGLE_USERNAME`.
2. `uv run --package premove-ml python -m premove_ml.kaggle_run data`, then `push --limit 200` as a Kaggle sample.
3. If the sample passes: `push`, then `status`. Report counts only. Later `fetch`.
4. Cowork reviews #48, #49, #50 in order. Then E4 (feat/dump-extract), which reuses the runner.
