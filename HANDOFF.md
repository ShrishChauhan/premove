# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-01
- Task: D3 follow-up PR 4, guest attempts become rows. Plan: `plans/the-d3-follow-up-*.md`.
- Branch: feat/browser-import-guest (PR #104, base main)
- Status: PR 4 done. CI green. The D3 follow-up is done.

## Done
- Migration `api/migrations/versions/fb84195c81a7_guest_sessions.py`: `sessions.guest_upload_id` (FK cascade, unique). Unique `(user_id, scheduled_for, guest_upload_id)` NULLS NOT DISTINCT. Downgrade deletes guest sessions first.
- `api/src/premove/db/models.py`: column, constraint, `GuestUpload` docstring.
- `api/src/premove/sessions/guest.py` (new): `convert_guest_uploads(conn, user_id)`.
- Called at the end of `upload_lines` (`games/imports.py`) and `guest_upload` (`profile/router.py`).
- `sessions/store.py` `save_session` conflict target adds `guest_upload_id`. `sessions/today.py` reads `guest_upload_id IS NULL`.
- `push/cues.py` unchanged. Tests prove decision 2: a guest session suppresses the reminder and counts as active.
- Tests: `test_guest_convert.py` (new), `test_schema_training.py`, `test_migrations.py`, `test_push_cues.py`.
- Docs: schema-v1.md, ARCHITECTURE.md, glossary.md, phase-d-decisions.md (D3 follow-up done), coach-and-scale-design.md 5.3, plan Status.

## In progress (exact stopping point)
- None. PR #104 waits for Cowork review.

## Decisions made
- Guest attempts take the upload's `created_at`. The session's `completed_at` uses it too.
- Guest-upload route docstring kept, so openapi.json does not change.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-01 D3 follow-up PR 4, 4 lines.
- merge-pr.ps1 switched this tree to main mid-session. The commit was moved back to the feature branch. Nothing reached main.

## Tests
- Local (Docker Postgres only): `api/tests` 562 passed, `workers/tests` 5 passed. mypy, ruff check and format clean. No openapi drift.
- CI on PR #104: python, web, e2e, docker, lint, secrets pass.

## Next step (first thing the next session does)
1. Cowork reviews `git diff main...feat/browser-import-guest`.
2. Shrish merges with tools/merge-pr.ps1.
3. Next session: pick the next roadmap task from docs/product/roadmap.md.
