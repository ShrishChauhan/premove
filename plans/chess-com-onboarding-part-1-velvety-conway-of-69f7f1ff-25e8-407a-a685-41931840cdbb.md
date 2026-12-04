# Chess.com onboarding, part 1: Google sign-in and accounts without Lichess

- Status: in progress. PR 1a done through step 16 (PR #131, CI green). PR 1b not started.
- Session: Chess.com onboarding part 1 of 3 (build order item 1 in `docs/product/chesscom-design.md`)
- Task: Google sign-in as a second sign-in method, with the 18+ gate. Accounts without a Lichess link work on every route. `users.email` is now written.
- Branch: `feat/google-signin` from main (PR 1a). `feat/google-signin-web` from main after 1a merges (PR 1b).
- Date: 2026-12-05

## Context
- Chess.com offers no sign-in for third-party apps. A Chess.com player needs another way to sign in (design section 3).
- Shrish decided on 2026-12-05: Google sign-in, no username proof, build before the soft launch. Build order items 1 to 3 now. Item 4 (both sites on one account) after launch.
- This reverses the settled "Lichess only in phase 1" choice. The decision records change in PR 1a.
- Today every account comes from Lichess. `users.email` exists in schema v1 but nothing writes it. Google sign-in writes it.

## Goal
- A visitor ticks "I am 18 or older", taps "Sign in with Google", and gets a Premove account with no Lichess link.
- That account works on every signed-in route: no 500, clear 404 or 422 where a Lichess account is needed.
- The privacy page, the data-deletion map and the authz tests cover the new data (`users.email`, `users.google_sub`).

## Design (plain language)

### Flow
Same shape as the Lichess flow in `api/src/premove/auth/oauth.py`.

1. `GET /auth/google/start?age_confirmed=true` stores state and a PKCE verifier in the existing `premove_oauth` cookie. It redirects to Google's consent screen with scope `openid email`.
2. Without `age_confirmed=true` it redirects to `/?signin=age` and sets no cookie. Same rule as Lichess.
3. While `GOOGLE_CLIENT_ID` or `GOOGLE_CLIENT_SECRET` is the placeholder, it redirects to `/?signin=unavailable`. Local dev stays usable without a Google client.
4. `GET /auth/google/callback` checks the state, trades the code for an access token (client secret plus PKCE verifier), then calls Google's userinfo endpoint for `sub`, `email` and `email_verified`.
5. It refuses an unverified email. It finds or creates the user by `google_sub`, sets `age_confirmed_at` on the first sign-in, creates our session and sets the session cookie.
6. Every failure redirects to `/?signin=failed` and writes no rows. Logs hold class names only, never codes, tokens or emails.

### Choices and why
- **Userinfo call, not ID token decoding.** We ask Google "who is this?" with the token we just received. It mirrors `read_account` for Lichess. It needs no JWT library and no signature check to explain.
- **No token revoke.** Revoking a Google token removes the app grant. Then every sign-in would show the consent screen again. We never store the token, and it expires in one hour.
- **Identity in `users.google_sub`, not `linked_accounts`.** `linked_accounts` holds games sources. Several queries read "all linked accounts of a user" as games sources (`games/router.py`, `privacy/tables.py`). A Google row there would be a source with no games. A unique nullable column on `users` keeps one meaning per table.
- **Match by `google_sub` only, never by email.** Matching by email could hand an account to whoever controls that address later.
- **Email write rule.** Store the lowercased email when no other user holds it. Otherwise store NULL. On each later sign-in, update to Google's current email under the same rule. The `email_lowercase` check and the unique key stay as they are.
- **Race.** Two first sign-ins with one `sub`: `INSERT ... ON CONFLICT (google_sub) DO NOTHING RETURNING id`, then read the winner. No savepoint needed.
- **Shared helpers.** `_check_state` and `_clear_oauth_cookie` in `oauth.py` become public (`check_state`, `clear_oauth_cookie`). A new `confirm_age(db, user_id)` holds the `age_confirmed_at` update for both flows.

## PR split
About 950 changed lines in total, so two PRs. Google sign-in stays off in every environment until real Google values exist, so no email is written between the two PRs.

- **PR 1a `feat/google-signin`:** API routes, migration, settings, tests, privacy page line, data-deletion map, decision records.
- **PR 1b `feat/google-signin-web`:** `GET /me` gains `email`, the no-Lichess route audit, the sign-in form with both buttons, the `unavailable` notice.

## Steps (in order, with file paths)

### PR 1a: `feat/google-signin`
1. `git switch main && git pull && git switch -c feat/google-signin`.
2. Settings. `api/src/premove/settings.py`: add `google_client_id: str = PLACEHOLDER`, `google_client_secret: str = PLACEHOLDER` and a `google_enabled` property. `production_problems` flags both while they hold the placeholder (see Decision 3).
3. `.env.example`: add `GOOGLE_CLIENT_ID=changeme` and `GOOGLE_CLIENT_SECRET=changeme` with a comment. Placeholders only.
4. Tests first: `api/tests/test_schema_accounts.py` gains `google_sub` cases (nullable, unique).
5. Model and migration. `api/src/premove/db/models.py`: `User.google_sub: Mapped[str | None] = mapped_column(unique=True)` with a comment. `alembic revision --autogenerate -m "users google_sub"` in `api/migrations/versions/`. Strip CR, then `ruff format` (lesson).
6. Tests first: `api/tests/test_google_oauth.py` with a `FakeGoogle` `httpx.MockTransport`, modelled on `api/tests/test_oauth.py`. Cases listed under Tests.
7. `api/src/premove/auth/google.py` (new): `GoogleAccount(sub, email, email_verified)`, `GoogleError`, `get_google_client`, `exchange_code`, `read_account`. Endpoint URLs as constants. Same error handling as `auth/lichess.py`: class names only.
8. `api/src/premove/auth/oauth.py`: rename `_check_state` to `check_state` and `_clear_oauth_cookie` to `clear_oauth_cookie`. Add `confirm_age`. The Lichess callback calls it. No behaviour change. `test_oauth.py` stays green.
9. `api/src/premove/auth/google_oauth.py` (new): router with prefix `/auth/google`, `start`, `callback`, `link_google`. Reuses the cookie helpers, `create_session` and `set_session_cookie`.
10. `api/src/premove/main.py`: `app.include_router(google_oauth_router)` beside `oauth_router` under "Public routes".
11. `api/tests/test_auth.py`: add `/auth/google/start` and `/auth/google/callback` to `PUBLIC_PATHS`.
12. `api/tests/test_settings_production.py`: placeholder Google values fail production. Real values pass.
13. Privacy page `web/app/privacy/page.tsx`: under "What we store when you sign in", add "If you sign in with Google: your Google account id and email address." Add a "Google access" line beside "Lichess access": no Google token kept, remove access in your Google account settings. Run `npm run format:check -w web`.
14. Docs (see Docs section).
15. Checks: `pytest -q --tb=short -p no:cacheprovider --basetemp <job tmp>` for the files under Tests, `ruff check`, `ruff format --check`, `mypy api/src api/tests`. Docker Postgres for the DB cases, stopped afterwards.
16. Commit, push `feat/google-signin`, open PR 1a with `gh pr create`. Confirm CI green. Run /handoff.

### PR 1b: `feat/google-signin-web` (after 1a merges)
1. `git switch main && git pull && git switch -c feat/google-signin-web`.
2. Tests first: `api/tests/test_auth_sessions.py` (or the existing `/me` test) checks that `GET /me` returns `email` for a Google user and `null` for a Lichess user.
3. `api/src/premove/auth/sessions.py`: `SessionUser.email`, selected in `load_session`. `api/src/premove/auth/router.py`: `Me.email: str | None`. Regenerate `packages/api-client/openapi.json` and `src/schema.d.ts`.
4. `api/tests/user_seed.py`: give bob an email (`bob@example.com`). The authz runner already fails on any "bob" text in A's answers, so `/me` leaks get caught.
5. Tests first: `api/tests/test_no_lichess.py`. A Google-only user calls every signed-in route. `EXPECTED: dict[(method, path), int]` holds the status today. A guard test checks that `EXPECTED` keys equal `signed_in_routes(create_app())`, like `test_every_signed_in_route_has_a_case`. Known now: `GET /games/import` 404, `POST /games/import` 404, `POST /guest-upload` 422. No case may return 500. If a route returns 500, fix it in this PR when the fix is small. Otherwise stop and report.
6. Web form. `web/app/sign-in.tsx`: one "I am 18 or older" box, two submit buttons. Lichess keeps `action`. Google uses `formAction="/api/auth/google/start"`. Both stay disabled until the tick. Tests first in `web/app/sign-in.test.tsx`.
7. `web/app/page.tsx`: `?signin=unavailable` shows "Google sign-in is not set up yet." (test id `signin-unavailable`). "Signed in as" falls back to `me.email` when `me.username` is null.
8. Web fixtures that build a `Me`: add `email` (lesson: new defaulted fields are required in TS). Files: `web/lib/auth/me.test.ts`, `web/app/account/account-view.test.tsx`, others found by `tsc`.
9. Docs: ARCHITECTURE "Sign-in" data flow names both providers. `web/` docs if touched. `npm run format:check -w web`.
10. Checks: the pytest files above, `npm run test -w web -- --run <changed tests>`, `npm run typecheck -w web`, `npm run lint -w web`. Playwright and `next build` run in CI.
11. Commit, push, open PR 1b, CI green, /handoff.

## Files to create or change

PR 1a
- New: `api/src/premove/auth/google.py`, `api/src/premove/auth/google_oauth.py`, `api/migrations/versions/<rev>_users_google_sub.py`, `api/tests/test_google_oauth.py`.
- Change: `api/src/premove/settings.py`, `api/src/premove/db/models.py`, `api/src/premove/auth/oauth.py`, `api/src/premove/main.py`, `.env.example`, `api/tests/test_auth.py`, `api/tests/test_schema_accounts.py`, `api/tests/test_settings_production.py`, `web/app/privacy/page.tsx`.
- Docs: listed below.

PR 1b
- New: `api/tests/test_no_lichess.py`.
- Change: `api/src/premove/auth/sessions.py`, `api/src/premove/auth/router.py`, `api/tests/user_seed.py`, `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts`, `web/app/sign-in.tsx`, `web/app/sign-in.test.tsx`, `web/app/page.tsx`, web `Me` fixtures, `ARCHITECTURE.md`.

## Tests (written first for chess logic)
No chess logic in this task. Tests still come first for the auth rules.

`api/tests/test_google_oauth.py` (PR 1a)
- `test_start_without_age_confirmation_redirects_home`: `/?signin=age`, no cookie.
- `test_start_while_unconfigured_redirects_unavailable`: placeholder settings give `/?signin=unavailable`, no cookie.
- `test_start_redirects_to_google_with_pkce`: client id, redirect URI, scope `openid email`, S256 challenge, state. Cookie set with the same flags as Lichess.
- `test_callback_signs_in_new_user`: one `users` row with `google_sub`, lowercased email, `age_confirmed_at` set. No `linked_accounts` row. Session cookie set.
- `test_token_request_sends_secret_and_verifier`: the fake checks the form.
- `test_second_sign_in_reuses_user_and_updates_email`.
- `test_second_sign_in_keeps_first_age_confirmed_at`.
- `test_email_held_by_another_user_stays_null`.
- `test_unverified_email_fails_without_rows`.
- `test_userinfo_without_sub_fails_without_rows`, `test_token_error_fails_without_rows`, `test_network_error_fails_without_rows`.
- `test_bad_state_fails_without_rows`, `test_callback_without_oauth_cookie_fails`, `test_state_works_once`.
- `test_google_token_is_never_stored`: no row text holds the token.
- `test_no_log_holds_code_verifier_token_or_email`.
- `test_link_google_twice_gives_one_user`, `test_link_google_race_keeps_winner`.
- `test_me_after_google_sign_in`: `GET /me` answers 200.

Other PR 1a tests
- `test_auth.py::test_every_route_requires_auth_except_public` with the two new public paths.
- `test_schema_accounts.py`: `google_sub` nullable and unique.
- `test_settings_production.py`: Google placeholders fail.
- `test_oauth.py`: unchanged and green after the helper rename.
- `test_privacy.py`: unchanged and green. `users` is already a user table.
- `test_migrations.py`: upgrade and downgrade run.

PR 1b tests
- `/me` returns `email`.
- `test_no_lichess.py`: every signed-in route for a Google-only user, plus its coverage guard.
- `test_authz.py`: unchanged cases, now with bob's email seeded.
- `web/app/sign-in.test.tsx`: both buttons disabled before the tick, enabled after. The Google button posts to `/api/auth/google/start`.

## Done means (each check has a command and its expected result)
PR 1a
- `pytest -q --tb=short api/tests/test_google_oauth.py api/tests/test_oauth.py api/tests/test_auth.py api/tests/test_schema_accounts.py api/tests/test_settings_production.py api/tests/test_privacy.py api/tests/test_migrations.py`: all pass, from the repo root.
- `ruff check`, `ruff format --check`, `mypy api/src api/tests`: clean.
- `npm run format:check -w web`: clean.
- CI on PR 1a: all jobs green.

PR 1b
- `pytest -q --tb=short api/tests/test_no_lichess.py api/tests/test_authz.py api/tests/test_auth_sessions.py`: all pass. No route returns 500 for a Google-only user.
- `npm run test -w web -- --run`, `npm run typecheck -w web`, `npm run lint -w web`: pass.
- CI on PR 1b: all jobs green, including the API client check and Playwright.

## Docs (what this change updates)
PR 1a
- `docs/product/design-notes.md`: under "Lichess first" add a dated line. Dec 5, 2026: Chess.com joins before the soft launch, with Google sign-in. Link `chesscom-design.md`.
- `docs/product/phase-f-decisions.md`: soft-launch cut line moves Chess.com support from "Out" to "In". Add Decision 9 (Shrish, Dec 5) with the four answers. Session plan gains rows CC1 to CC3 before F11 (Decision 5).
- `docs/product/chesscom-design.md`: status becomes "decided, Dec 5, 2026". Section 10 records the answers. Note that `linked_accounts` needs a change for shared usernames (part 2).
- `docs/product/roadmap.md`: move "Chess.com support" from "Later" to Phase F.
- `docs/reference/data-deletion.md`: `users` row now holds `email` and `google_sub`. New "Google" lines: no Google token kept, deletion does not touch the Google account, remove access in Google account settings.
- `docs/reference/schema-v1.md`: `users.google_sub` and when `users.email` is written.
- `docs/reference/environment.md`: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`.
- `ARCHITECTURE.md`: auth module row names Google sign-in. Invariant "Only `/healthz` and the two Lichess sign-in routes" lists four sign-in routes.
- `api/README.md`: sign-in section names the Google routes and the redirect URI `{APP_URL}/api/auth/google/callback`.
- `docs/how-to/`: new `set-up-google-sign-in.md` with Shrish's console steps (create a Web client, add redirect URIs, publish the consent screen with `openid` and `email` only).
- `docs/reference/glossary.md`: no change unless a new term appears.

PR 1b
- `ARCHITECTURE.md` "Sign-in" data flow: both providers, one age box.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **PR split.** (a) Two PRs: 1a API and docs, 1b `/me`, no-Lichess audit and web form. (b) One PR of about 950 lines. Recommend (a). It keeps each PR near the 400-line rule. Google sign-in stays off until real values exist, so the gap between PRs is safe.
2. **Where the Google identity lives.** (a) `users.google_sub`, unique and nullable. (b) A `linked_accounts` row with provider `google`. Recommend (a). `linked_accounts` means "games source", and several queries read it that way.
3. **Production and Google placeholders.** (a) Production refuses to start while the Google values are placeholders, like the Lichess client id. (b) Production starts and the button shows "not set up yet". Recommend (a). You decided Google ships before the soft launch, so a missing value is a deploy mistake. The cost: create the Google OAuth client before the F8 deploy.
4. **What we ask Google for.** (a) `openid email` only. (b) Also `profile` for a name and photo. Recommend (a). Less personal data. The home page shows the email when there is no Lichess name.
5. **Where parts 1 to 3 sit in Phase F.** Recommend three new session rows, CC1 to CC3, before F11 in `phase-f-decisions.md`. F11 (go-live) then waits for them.
6. **CLAUDE.md "Fixed decisions".** Its line "Lichess only in phase 1" becomes stale. Recommend PR 1a changes it to "Lichess and Chess.com before the soft launch (docs/product/chesscom-design.md). Web (Next.js PWA) first." CLAUDE.md is your file, so this needs your yes.

Your steps outside the code (not decisions):
- Create the Google OAuth client before F8 (how-to from step 14). Put the real values in `.env` once, before production.
- Fill in the Chess.com authentication Google Form now, since this work starts (design Decision 4).
- Save the Chess.com Legal email as a PDF in the repo (design section 11).

## Outline: part 2 (Chess.com link and browser import, with the rating map)
Planned in its own session. Likely three PRs.
- Re-test browser access to the Chess.com PubAPI first (design risk 2).
- Data: `linked_accounts.provider` check adds `chesscom`. The `(provider, provider_user_id)` unique key blocks shared usernames, which the no-proof decision allows. Replace it with a partial unique index for Lichess only. `games.speed` mapping: Chess.com `daily` becomes `correspondence`.
- API: `PUT /linked-accounts/chesscom` with a username (format check only, no proof). `GET` and `POST /games/import/chesscom`: same cooldown and caps. `importer/chesscom.py` maps one archive game to a `games` row with `provider = chesscom`. Chess.com `accuracies` are dropped.
- Browser: `web/lib/chesscom/games.ts` reads archives newest first, serial requests, until 100 games on the first import. `web/lib/import/` gains the Chess.com path.
- Analysis: the pending list returns raw PGN for Chess.com games. `packages/chess-core` and `chess-core-py` parse PGN with `%clk`, with shared fixtures.
- Rating map: a per-time-class table from a published comparison, applied in `sessions/store.load_inputs`. Players still see their own Chess.com rating.
- Copy: "Premove is not affiliated with Chess.com" wherever the name appears. Privacy page: Chess.com username and games.
- Tests: authz cases for each new route. The no-Lichess audit gains the Chess.com routes.

## Outline: part 3 (the guest report for Chess.com usernames)
- Landing page gains a site choice: Lichess or Chess.com.
- `runReport` takes a provider. The Chess.com fetcher from part 2 feeds the same engine pool and report builder.
- The guest record in IndexedDB keys by provider and username.
- `POST /guest-upload` checks the report's provider and username against the user's linked account for that provider.
- E2E: one Playwright spec for a Chess.com guest report, with a mocked PubAPI.

## Risks and things out of scope
- Out of scope: Chess.com linking and import (part 2), the Chess.com guest report (part 3), both sites on one account and Google on an existing Lichess account (part 4), email magic links.
- A Google-only user has no games source until part 2. The home page and session page work but have nothing from their games. Parts 1 to 3 all ship before the soft launch, so no real user sees this state.
- A Lichess guest report on a device where the user then signs in with Google gets the guest upload "refused" message. Part 3 revisits the guest upload.
- Two different Google accounts claiming one email in the same instant fail one sign-in with a unique-key error (500, no rows). Google assigns one address to one account at a time, so this needs an address reassignment mid-request.
- No signature check on anything from Google. We read identity only from the userinfo endpoint over TLS with a token we just received.
- Google's consent screen in "Testing" mode allows only listed test users. The how-to says to publish it. `openid` and `email` need no Google verification review.
- Local manual test of real Google sign-in needs real values in `.env`. CI and local tests use a mocked transport. The first real check happens when Shrish sets the values.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- New external service: Google OAuth 2.0 (sign-in only). Reason: Chess.com has no third-party sign-in, and Shrish chose Google. Free. Existing tools: only Lichess sign-in.
- New code dependency: None. `httpx` already does the calls. No JWT library, because we use the userinfo endpoint.
- New top-level folder: None.

## Review (Cowork, 2026-12-05)

Verdict: approved. No required changes. Decision 6 needs Shrish's yes before PR 1a edits CLAUDE.md.

### Decisions
- 1: (a) two PRs. Agreed.
- 2: (a) `users.google_sub`. Agreed. Keeping `linked_accounts` as "games sources only" prevents a class of bugs in import and deletion.
- 3: (a) production refuses Google placeholders. Agreed. It turns a forgotten secret into a failed deploy, not a broken button.
- 4: (a) `openid email` only. Agreed.
- 5: CC1 to CC3 before F11. Agreed.
- 6: Cowork recommends yes. Wait for Shrish.

### Notes, not blocking
- Both flows share the `premove_oauth` cookie. Store the provider in it and have each callback refuse the other provider's cookie, with one test per direction. A Lichess state reaching the Google callback fails today only at token exchange. A direct check fails earlier and says why.
- One person can now hold two accounts: Lichess sign-in and Google sign-in create separate users until part 4. Before launch, the sign-in form should say "Use the same button each time." A one-line hint, PR 1b.
- `user_seed.py` gaining bob's email strengthens the authz text check. Keep the "bob" marker test case-insensitive so `Bob@example.com` variants are caught.
- The no-Lichess audit with its own coverage guard is the right shape. Same pattern as the privacy and authz guards.
