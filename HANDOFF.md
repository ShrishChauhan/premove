# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-05
- Task: Chess.com onboarding part 2, PR 2b (link and import API). Plan: `plans/pasted-content-id-6552-pickup-kind-parasol-of-bb987887-862d-40ca-9043-48740acb8e5d.md`.
- Branch: feat/chesscom-link-api. PR #134 open, CI green. Rebased on main after #133 merged.
- Status: PR 2b done. Waits for Cowork diff review and merge. 2c not started.

## Done
- Clock rule: `Game.provider` in chess-core `types.ts` and `types.py`. `timeSpentCs`/`time_spent_cs` add the increment on plies 0 and 1 for `chesscom`. Tests on `blitz-increment-mate`.
- Migration `fbe12e487962`: provider check allows `chesscom`, partial index `uq_linked_accounts_lichess_user`, unique `uq_linked_accounts_user_id_provider`. `auth/oauth.py` `link_account` uses `index_where`.
- `games/linked.py`: `GET /linked-accounts`, `PUT /linked-accounts/chesscom` (409 for Lichess users, new name deletes old row and `game_exports` by prefix, drops today cache).
- `importer/chesscom.py`: `chesscom_row`, `STORED_KEYS` whitelist. `sync.import_lines` takes `provider` and `read_row`.
- `games/imports.py`: `GET`/`POST /games/import/chesscom` via `_plan`/`_upload`. No guest conversion for Chess.com.
- `games/router.py`: `PendingGame.provider`, `_replay(export, provider)`.
- `sessions/store.py` `_game_ratings` maps through `lichess_scale`.
- `user_seed.py` seeds a Chess.com link and game. `test_authz.py` and `test_no_lichess.py` cover the 4 routes.
- API client regenerated. Web fixtures gain `provider`. Privacy page Chess.com lines. Docs: schema-v1, data-deletion, ARCHITECTURE, glossary, phase-f CC2 row.

## In progress (exact stopping point)
- None. Plan 2b steps 1 to 15 done.

## Decisions made
- The 429-plan test moves to 2c step 3. 2b has no browser fetcher.
- Lichess `Game.provider` stays unset in TS and defaults to `lichess` in Python.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-05 chesscom-link-api, 4 lines. 2c must swap the privacy page literal for `NOT_AFFILIATED`.
- `docs/design/` and `Claude outputs/` stay untracked. Not this task's files.

## Tests
- `pytest api/tests` (repo root, Docker Postgres): 970 passed. Docker stopped.
- `pytest packages/chess-core-py/tests`: 261 passed. chess-core vitest: 208 passed.
- ruff, ruff format, mypy api and chess-core-py clean. Web typecheck clean. CI on #134 green.

## Next step (first thing the next session does)
1. Shrish merges #134 with tools/merge-pr.ps1 after Cowork review.
2. Build PR 2c `feat/chesscom-import-web` from main (plan steps 2c 1 to 11).
