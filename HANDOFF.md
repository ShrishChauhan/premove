# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-03
- Task: F6 privacy, PR 2 of 3 (deletion and export API). Plan `plans/f6-pr-2-on-binary-bachman-of-869adb65-bb53-4f93-83f5-766370de4bd4.md`.
- Branch: feat/privacy-delete. PR #127 open, CI green.
- Status: PR 2 done. Waits for Cowork diff review and merge. PR 3 not started.

## Done
- `api/src/premove/privacy/tables.py`: `USER_TABLES` (18 owner filters), `SHARED_TABLES`, `EXPORT_LEAVES_OUT`, `SECRET_COLUMNS`.
- `privacy/store.py`: `delete_user` (keys, user delete, auth_tokens by email, unshared `game_exports` via one array param). `export_user`.
- `privacy/router.py`: `require_app_origin`, `POST /me/delete` (303 to `{app_url}/?deleted=1`), `GET /me/export` (attachment). Added to `MODULE_ROUTERS`.
- Cowork notes applied: local-dev Origin line and no CORS on `/me/*` in `docs/reference/data-deletion.md`. Only `games.game_key` names `game_exports` keys (grepped).
- API client regenerated. Docs: data-deletion.md, ARCHITECTURE, glossary, rate-limits, docs/README, F9 row.

## In progress (exact stopping point)
- None. PR 2 complete.

## Decisions made
- None new. Decisions 1 to 6 hold.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-03 F6 PR 2, 3 lines.
- `docs/design/` and `Claude outputs/` stay untracked on disk. Not this task's files.

## Tests
- `api/tests/test_privacy.py`: 17 passed. Full API suite (Docker up): 795 passed. ruff, format, mypy clean.
- `npm run typecheck -w @premove/web`: pass.
- CI on #127: all jobs green, e2e included. chess-core-py and ml skipped (paths). Docker stopped.

## Next step (first thing the next session does)
1. Shrish merges #127 with tools/merge-pr.ps1 after Cowork review.
2. /pickup F6 PR 3 `feat/privacy-page` from main: `/privacy`, `/account`, deleted notice. Parent plan "PR 3 design".
