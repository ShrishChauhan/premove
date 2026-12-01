# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: D3 follow-up PR 1, browser import API. Plan: `plans/the-d3-follow-up-*.md` (option A order).
- Branch: feat/browser-import-api (PR #101, base main)
- Status: PR 1 done. CI green. PRs 2 to 4 not started.

## Done
- `api/src/premove/games/imports.py` (new): `GET /games/import` gives `ImportPlan`, `POST /games/import` takes `ImportUpload`, returns 201 `ImportResult`. `ImportRoute` caps the body at 8 MiB.
- Change 2: `IMPORT_COOLDOWN` (5 min) gives 429 with Retry-After on both routes. POST locks the account row.
- `importer/sync.py`: `import_lines`, `since_for`, `max_for`, `NEXT_SYNC_MAX_GAMES = 200`. `sync_account` calls `import_lines`.
- Change 3: `import_lines` inserts `games` first, writes raw lines only for new games.
- `importer/store.py`: `game_key(provider, game_id, account_id)` gives `lichess/{account_id}/{game_id}`.
- `games/schemas.py`: `ImportPlan`, `ImportUpload`, `ImportResult`. `main.py` registers the router.
- `packages/api-client` regenerated. ARCHITECTURE.md, phase-d-decisions.md, design-notes.md updated.

## In progress (exact stopping point)
- None. PR #101 waits for Cowork review.

## Decisions made
- A repeated game id in one upload keeps its first line and counts as skipped.
- `test_sync.py`: shared game now stores 2 exports, second run sends `max=200`.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 D3 follow-up PR 1, 4 lines (3 for Cowork).

## Tests
- CI python job: 550 passed. web, e2e, docker, lint, secrets pass.
- Local: ruff, ruff format, mypy clean. DB tests not run locally: desktop app open, 0.9 GB free.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/browser-import-api`.
2. Shrish merges with tools/merge-pr.ps1.
3. Next session: PR 2 `feat/browser-import-web` from main, with required change 1 (`/session` import).
