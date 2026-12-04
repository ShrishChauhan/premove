# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-05
- Task: Chess.com onboarding part 1, PR 1a (Google sign-in API). Plan: `plans/chess-com-onboarding-part-1-velvety-conway-of-69f7f1ff-25e8-407a-a685-41931840cdbb.md`.
- Branch: feat/google-signin. PR #131 open, CI green.
- Status: PR 1a done. Waits for Cowork diff review and merge. PR 1b not started.

## Done
- New `api/src/premove/auth/google.py` (`exchange_code`, `read_account`, `GoogleError`) and `auth/google_oauth.py` (`start`, `callback`, `link_google`, `find_google_user`).
- `auth/oauth.py`: cookie holds `<provider>.<state>.<verifier>`. Public `check_state`, `clear_oauth_cookie`, new `set_oauth_cookie`, `confirm_age`.
- Migration `217aebac92cf_users_google_sub.py` (hand-written). `User.google_sub` unique, nullable.
- Settings `google_client_id`, `google_client_secret`, `google_enabled`. Production refuses placeholders. `.env.example` placeholders.
- Tests: new `test_google_oauth.py`. Cross-provider cookie test in each callback file. Schema, settings, PUBLIC_PATHS cases.
- API client regenerated. Privacy page Google lines. Docs, how-to `set-up-google-sign-in.md`, CLAUDE.md Decision 6 line.

## In progress (exact stopping point)
- None for PR 1a. Plan PR 1b steps 1 to 11 remain.

## Decisions made
- Shrish approved Decisions 1 to 6 as recommended.
- Google users get `display_name` NULL (no `profile` scope).

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-05 google-signin, 3 lines.
- `docs/design/` and `Claude outputs/` stay untracked on disk. Not this task's files.

## Tests
- Local, Docker Postgres: full `pytest api/tests` 857 passed. Docker stopped after.
- `ruff check`, `ruff format --check`, `mypy api/src api/tests`, `npm run format:check -w web`: clean.
- CI on #131: all jobs green. chess-core-py and ml skipped (paths).

## Next step (first thing the next session does)
1. Shrish merges #131 with tools/merge-pr.ps1 after Cowork review.
2. /pickup PR 1b on `feat/google-signin-web` from main. Add the "Use the same button each time" hint (Cowork note).
