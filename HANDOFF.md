# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-22
- Task: Session E0 (ML workspace and puzzle data), plan plans/start-session-e0-from-fuzzy-duckling.md
- Branch: feat/ml-setup (PR #32)
- Status: done. CI green on all 8 jobs.

## Done
- `ml/` uv workspace member `premove-ml` (duckdb, mlflow). ADR 0013. Dockerfiles copy `ml/pyproject.toml` only.
- `premove_ml.puzzles`: `download` (`.part` then rename), `build` (DuckDB 2 GB, 2 threads), `check`, `main` (manifest, MLflow run).
- `premove_ml.split`: `split_of`, `SPLIT_SQL`, rule v1. `premove_ml.tracking`: `start_run`, SQLite store in `ml/mlruns/`.
- CI `ml` path rule and job. `ml/README.md`, `ml/model-cards/TEMPLATE.md`, glossary, ARCHITECTURE, how-to.
- Real build: 6,157,341 rows (matches the site). Train 4,925,976, validation 616,750, test 614,615. 60.5 s.

## In progress (exact stopping point)
- None. Waiting for Cowork review of PR #32.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- Review changes 1 to 7 applied. Decisions 1 to 4 as recommended.
- `DailyDate` (11th source column, Unix ms) read as BIGINT.
- Python CI job now installs duckdb and mlflow too (uv 0.13 syncs every member).

## Files changed
- `ml/**`, `pyproject.toml`, `uv.lock`, `.gitignore`, `api/Dockerfile`, `workers/Dockerfile`, `.github/scripts/ci-changes.sh`, `.github/workflows/ci.yml`.
- Docs: ADR 0013 and index, ARCHITECTURE.md, README.md, add-a-ci-path-rule.md, glossary, phase-d and phase-e decisions, roadmap, design-notes, logs.

## Open problems / failing tests
- No failing tests. ml 17 passed, mypy clean. api and workers 79 passed, mypy clean. Pre-commit all hooks pass.
- Issues logged: DailyDate column, fixture `#` quoting, python job installs ML libs, PR over 400 lines.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/ml-setup`. Shrish merges PR #32 with Squash and merge.
2. Plan E1 (feat/theme-rules). Ask Shrish Phase E decision 2 (python-chess) first.
3. Still open from C7a: the phone run for ADR 0012 follow-up C7a.
