# Plan: feat/google-e2e (issues-log 2026-12-05 chesscom-import-web, option a)

## Goal
Cover Google sign-in, the Chess.com link, the browser import and the home link prompt in e2e.

## Steps
1. settings.py: add `google_auth_url`, `google_token_url`, `google_userinfo_url`. Defaults are Google's real URLs.
2. production_problems names each Google URL field that differs from its default. Tests in test_settings_production.py.
3. google.py and google_oauth.py read the URLs from settings. test_google_oauth.py imports the defaults from settings.
4. `.env.example` lists the three URLs with the real defaults.
5. web/e2e/fake-google.mjs on port 8091: consent, token (PKCE plus secret check), userinfo. A `fake_google_sub` cookie picks the account.
6. playwright.config.ts starts the fake and sets the Google env on the API.
7. sign-in.spec.ts: the "not set up" test now opens `/?signin=unavailable` directly. The API redirect stays covered by test_google_oauth.py.
8. web/e2e/chesscom-import.spec.ts: sign in with Google as a fresh sub, see the home prompt, follow it to /account, link a name (api.chess.com mocked by page.route), open home, check the upload answer and that the prompt is gone.
9. issues-log: mark the two open chesscom-import-web lines fixed.

## Status
Done. All 9 steps built. PR #136 CI green.

## No new dependency, service or folder. About 250 changed lines.

## Cowork Review
Shrish asked for a short plan check, then build, in the task message (2026-12-05).
