# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-05
- Task: Chess.com onboarding part 1, PR 1b (Google sign-in on the web). Plan: `plans/chess-com-onboarding-part-1-velvety-conway-of-69f7f1ff-25e8-407a-a685-41931840cdbb.md`.
- Branch: feat/google-signin-web. PR #132 open, CI green.
- Status: part 1 done. PR 1b waits for Cowork diff review and merge.

## Done
- `auth/sessions.py`: `SessionUser.email`, read in `load_session`. `auth/router.py`: `Me.email`.
- `web/lib/auth/me.ts`: new `signedInText(me)`. Used in `web/app/page.tsx` and `web/app/account/account-view.tsx`.
- `web/app/sign-in.tsx`: Google button with `formAction="/api/auth/google/start"`, same 18+ box. Hint "Use the same button each time."
- `web/app/page.tsx`: `?signin=unavailable` notice, test id `signin-unavailable`.
- New `api/tests/test_no_lichess.py`: `EXPECTED` per signed-in route, plus coverage guard in both app modes.
- `test_authz.py`: comment on the lowercase "bob" check. Bob's email was already seeded in F6.
- API client regenerated. ARCHITECTURE "Sign-in" flow covers both providers. New E2E case in `web/e2e/sign-in.spec.ts`.

## In progress (exact stopping point)
- None. Plan PR 1b steps 1 to 11 done.

## Decisions made
- Cowork confirmed `display_name` NULL for Google users.
- The audit seeds training settings first, so cases show the missing Lichess account, not "Setup not done".

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-05 google-signin-web, 4 lines. One open: fresh-user 404/409 before setup, Cowork to accept.
- `docs/design/` and `Claude outputs/` stay untracked on disk. Not this task's files.

## Tests
- Local, Docker Postgres: full `pytest api/tests` 883 passed. Docker stopped after.
- `ruff check`, `ruff format --check`, `mypy api/src api/tests`: clean.
- Web: sign-in, me, account-view, page tests 24 passed. `typecheck`, `lint`, `format:check`: clean.
- CI on #132: all jobs green, e2e included. chess-core-py and ml skipped (paths).

## Next step (first thing the next session does)
1. Shrish merges #132 with tools/merge-pr.ps1 after Cowork review.
2. /pickup CC2: Chess.com link and browser import (plan outline "part 2").
