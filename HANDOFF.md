# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-03
- Task: F6 privacy, PR 1 of 3 (18+ age gate). Plan `plans/phase-f-session-f6-whimsical-map-of-d42130d5-302d-42fb-8ef1-1842cbf5ce57.md`.
- Branch: feat/privacy. PR #126 open, CI green.
- Status: PR 1 done. Waits for Cowork diff review and merge. PR 2 and PR 3 not started.

## Done
- `auth/oauth.py`: `start(age_confirmed: bool = False)` redirects to `/?signin=age`, no cookie, when false. `callback` sets `users.age_confirmed_at` only when NULL.
- `db/models.py` `User.age_confirmed_at`. Migration `4f62e8be8219_users_age_confirmed_at.py`.
- `web/app/sign-in.tsx` `SignIn`: uncontrolled 18+ box read on mount, button disabled until ticked, `aria-describedby` to "Tick the box to sign in.".
- 7 links replaced. `SIGN_IN` export removed. `GuestSignIn` now wraps `SignIn`.
- `web/app/page.tsx`: 18+ landing line, `signin-age` notice.
- E2E specs tick the box. `sign-in.spec.ts` adds a disabled check and a bare-start check.
- API client regenerated. Docs: ARCHITECTURE.md, glossary, schema-v1.md.

## In progress (exact stopping point)
- None. PR 1 complete.

## Decisions made
- Decisions 1 to 6 as recommended (Shrish, 2026-12-02).
- Origin check on `POST /me/delete` and the F9 retention line go in PR 2, as Shrish said.

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-03 F6 PR 1, 4 lines.
- `docs/design/` and `Claude outputs/` stay untracked on disk. Not this task's files.

## Tests
- API (Docker up): oauth, schema_accounts, migrations, rate_limit, auth: 56 passed. ruff, mypy clean.
- Web: 512 passed. Touched files rerun at handoff: 59 passed. lint, typecheck, format:check clean.
- CI on #126: all jobs green, e2e included. Docker stopped.

## Next step (first thing the next session does)
1. Shrish merges #126 with tools/merge-pr.ps1 after Cowork review.
2. /pickup F6 PR 2 `feat/privacy-delete` from main. Include the Origin check and the F9 retention line.
