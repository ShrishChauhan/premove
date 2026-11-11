# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-11-11
- Task: Session E4 (dump extraction job), plan plans/start-session-e4-from-woolly-harbor.md
- Branches: feat/dump-extract (PR #52), feat/dump-extract-kaggle (PR #53, base #52), feat/dump-extract-run (PR #54, base #53)
- Status: done. Full run finished on Kaggle and is fetched.

## Done
- `ml/src/premove_ml/dump_extract.py`: streaming filter, shard rule v1, no_eval count, same-file check, early stop, Range resume (also after a clean early close), sha256 check.
- `kaggle_run.py` job table (`--job theme|dump`, `--shard-games`). `ml/kaggle/kernel.py` reads module and inputs from job.json.
- Full run (kernel version 3, commit 38b8f46): 95,395,628 games, 1,184,986 kept, 84,843,646 rows, 100 parse skips, 7.3 h. sha256 matches Lichess.
- `fetch`: 96 shards in `ml/data/dumps/positions-v1/2026-10/` (2.51 GB). DuckDB counts match the manifest. MLflow run 6789f7057b7f42579bd85bc9e12f803b.
- Data card final: `ml/model-cards/dump-positions.md`.

## In progress (exact stopping point)
- None. PRs #52, #53, #54 wait for Cowork review.

## Decisions made
- All 5 plan decisions accepted as recommended (Cowork review).

## Open problems / failing tests
- No failing tests.
- Kernel version 2 stopped at 1.34 GB on an early stream close. Fixed in a27123d.
- Lichess caps downloads near 1.2 MB/s per connection. A faster month needs parallel Range downloads (future plan).
- Test split rows exist. Only the final score of E5 and E6 may read them.

## Tests
- `uv run pytest ml/tests -q`: 137 passed on part 1. `test_dump_extract.py`: 40 passed after the fix. `test_kaggle_run.py`: 15 passed. ruff and mypy clean.

## Next step (first thing the next session does)
1. Cowork reviews #52, then #53, then #54. Shrish merges in that order.
2. D2 and D3. Then E2b (LightGBM on `theme-v1` shards).
3. E5 and E6 read the dump shards with DuckDB or Polars lazy scans, never pandas.
