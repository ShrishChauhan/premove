# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-10
- Task: Session E4 (dump extraction job), plan plans/start-session-e4-from-woolly-harbor.md
- Branches: feat/dump-extract (PR #52), feat/dump-extract-kaggle (PR #53, base #52), feat/dump-extract-run (PR part 3, base #53)
- Status: full Kaggle run relaunched (kernel shrishchauhan/premove-dump-extract version 3, commit 38b8f46, RUNNING).

## Done
- `ml/src/premove_ml/dump_extract.py`: streaming filter, shard rule v1, no_eval count, same-file check, early stop, Range resume, sha256 check.
- `kaggle_run.py` job table (`--job theme|dump`, `--shard-games`). `ml/kaggle/kernel.py` reads module and inputs from job.json.
- Laptop slice and Kaggle sample (200,000 games, shard 50,000) match on every shard: 2,394 kept, 8,910 no-eval, 170,481 rows.
- Data card draft `ml/model-cards/dump-positions.md`.

## In progress (exact stopping point)
- Version 2 failed: read 1.34 GB of 31 GB, then http.client returned b"" and the sha256 check stopped it. Fixed in a27123d (Range resume on early close). Version 3 runs, estimate about 1.7 h.

## Decisions made
- All 5 plan decisions accepted as recommended (Cowork review).

## Open problems / failing tests
- No failing tests. Issues: puzzles.py imports mlflow (USER_AGENT moved to premove_ml/__init__.py). Early stream close (fixed).

## Tests
- `uv run pytest ml/tests -q`: 137 passed on part 1. `test_dump_extract.py`: 40 passed after the fix. `test_kaggle_run.py`: 15 passed on part 2. ruff and mypy clean.

## Next step (first thing the next session does)
1. Cowork reviews PRs #52, #53, part 3. Shrish merges in order.
2. `kaggle_run status --job dump --user shrishchauhan`. If ERROR, read the kernel log first. When complete: `kaggle_run fetch --job dump --user shrishchauhan`.
3. Fill full counts, sha256, commit and MLflow id in `ml/model-cards/dump-positions.md`. Then D2 and D3, then E2b.
