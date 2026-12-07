# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-07
- Task: H0a, dump positions v2 (plan `plans/h0-implicit-attempts.md`, self-reviewed).
- Branch: feat/implicit-attempts-dump. Committed locally. Not pushed: waits for Shrish's OK.
- Status: built and reviewed. Phase F is on hold (no budget phones for F12a). G and H go ahead.

## Done
- `ml/src/premove_ml/dump_extract.py`: `POSITIONS_VERSION` v2, `MIN_ELO` 800, `player_key()`, columns `mover_id`, `opp_id`, `played_on`. A bad `UTCDate` counts as `bad_header`.
- Tests: band edges, keys across colours and case, game date, schema. Folder paths follow the version.
- `ml/model-cards/dump-positions.md`: v2 section with the laptop slice numbers.
- `docs/product/design-notes.md`: Phase F hold and the v2 decision.

## In progress (exact stopping point)
- H0a plan steps 1 to 5 done. Step 6 left: push, PR, CI, merge, then `kaggle_run push --job dump` from main.

## Decisions made
- One Kaggle run for all players rated 800 or more, month 2026-10. 5,000 players, 2,500 per band, for H0b.
- `played_on` added now, so H0b and H2 need no second run of the same month.
- E5, E6 and coach eval keep reading `positions-v1`.

## Open problems / failing tests
- No failing tests.
- Issues: none.
- Kaggle push overwrites the dump kernel's latest output. v1 data is already on the laptop and kernel version 3 keeps it.

## Tests
- `pytest ml/tests`: 309 passed. ruff and mypy clean.
- Slice run, first 20,000 raw games: 639 games, 40,327 rows, 1,194 players.

## Next step (first thing the next session does)
1. With Shrish's OK: push, open the PR, merge after CI, then launch the Kaggle dump job (about 7.5 h).
2. H0b on `feat/implicit-attempts` from main: attempts module, tests first on fixture games.
3. Then G0 and G1, one H session per two G sessions.
