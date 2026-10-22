# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-10-22
- Task: Session D1 (Lichess sign-in), plan plans/start-session-d1-from-gentle-torvalds.md
- Branch: feat/lichess-oauth (PR #38), feat/lichess-oauth-flow on it (PR #39), feat/lichess-oauth-web on that (PR #40)
- Status: done. CI green on all 9 jobs of all three PRs.

## Done
- #38: `auth_sessions`, `guest_uploads` + migration `3167c7a6d828`. `db/session.py` (`get_db`, `Db`). `auth/sessions.py`, `require_user` reads `premove_session`, `GET /me`, `POST /auth/sign-out`.
- #39: `auth/pkce.py`, `auth/lichess.py` (`exchange_code`, `read_account`, `revoke_token`), `auth/oauth.py` (`start`, `callback`, `link_account`). httpx in API deps.
- #40: `profile/router.py` (`POST /guest-upload`, `LimitedBodyRoute`), `web/next.config.ts` `/api` rewrite, `web/lib/auth/me.ts` (`getMe`), `web/app/page.tsx`, `web/e2e/fake-lichess.mjs`, `sign-in.spec.ts`.

## In progress (exact stopping point)
- None. Real Lichess sign-in checked by Shrish: works, no app registration. Waiting for Cowork review of #38, #39, #40.

## Decisions made (also logged in docs/product/design-notes.md if they change a plan)
- Review changes 1 to 6 applied. Decisions 1 to 4 as recommended. Design note added.

## Files changed
- API: `main.py`, `settings.py`, `db/models.py`, `auth/*`, `profile/router.py`, `api/pyproject.toml`, `uv.lock`, 4 new test files, `conftest.py`.
- Web: `next.config.ts`, `app/page.tsx`, `playwright.config.ts`, `Dockerfile`, `lib/auth/`, `e2e/`. Client regenerated.
- Docs: ARCHITECTURE, schema-v1, environment, glossary, api and web READMEs, phase-d decisions, issues log, CLAUDE.md lessons.

## Open problems / failing tests
- No failing tests. pytest 129 passed. Web vitest 61 passed. Playwright 11 passed, 1 skipped (lab bench).
- Issues logged: PR sizes 860, 688, 572. Uvicorn access log holds the OAuth code. Dev DB keeps a fakeuser row.
- Re-copy `.env.example` to `.env` (new: APP_URL, COOKIE_SECURE, LICHESS_URL, LICHESS_CLIENT_ID).

## Next step (first thing the next session does)
1. Shrish: re-copy `.env.example` to `.env` (the copy was not done this session).
2. Cowork reviews #38, #39, #40 in order. Merge #38: `gh pr merge 38 --squash` (no `--delete-branch`).
3. `gh pr edit 39 --base main`. On feat/lichess-oauth-flow: `git merge origin/main`, push, green CI, `gh pr merge 39 --squash`.
4. Same for #40 with `--delete-branch`. Then `git push origin --delete feat/lichess-oauth feat/lichess-oauth-flow`.
5. Then plan D2 (feat/setup-flow). Still open: the C7a phone run for ADR 0012.
