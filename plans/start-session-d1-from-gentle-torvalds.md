# Session D1: Lichess sign-in

- Status: done (all steps. Step 29: Shrish signed in on lichess.org, no registration needed)
- Session: D1
- Task: Lichess OAuth with PKCE, our own cookie session, `GET /me`, sign-out, guest upload endpoint, plain sign-in screen
- Branch: `feat/lichess-oauth` (part 1), `feat/lichess-oauth-flow` on it (part 2), `feat/lichess-oauth-web` on that (part 3)
- Date: 2026-10-22

## Context (from HANDOFF.md)
- D0 is done and merged: #35, #36, #37 are on main (`d651371`). CI green.
- No open failing tests. Open issues: D0 PR sizes, coverage set keys on name only.
- Still open outside D1: the C7a phone run for ADR 0012.
- Next step: plan D1 from `docs/product/phase-d-decisions.md`, row D1.
- Today `require_user` rejects every request (`api/src/premove/auth/dependencies.py`). The API has no DB session dependency and no outbound HTTP client yet.

## Goal
- A visitor signs in with Lichess. The API links the Lichess account, drops the Lichess token and sets our own session cookie.
- `GET /me` returns the signed-in user. Sign-out ends the session.
- `POST /guest-upload` stores the guest report and first-session attempts once per client id.
- The landing page shows "Sign in with Lichess" or "Signed in as <name>" with a sign-out button.
- Done means (row D1): API tests cover the flow with a mocked Lichess. Playwright signs in, sees the username, signs out.

## Design in plain words
- **One origin for web and API.** `web/next.config.ts` rewrites `/api/:path*` to `API_URL`. The browser only talks to the web origin. The cookie lives there. No CORS. The API routes keep their paths (`/auth/...`, `/me`).
- **PKCE start** (`GET /auth/lichess/start`, public). Make a random `state` and a 64-char `code_verifier`. Challenge = base64url(SHA-256(verifier)). Put both in a cookie `premove_oauth`: httpOnly, SameSite=Lax (Strict drops it on the way back from lichess.org), path `/`, Max-Age 600, Secure from `COOKIE_SECURE`. The callback clears it on every outcome, so a state works once. Redirect to `{LICHESS_URL}/oauth` with `response_type=code`, `client_id`, `redirect_uri={APP_URL}/api/auth/lichess/callback`, `code_challenge_method=S256`, `code_challenge`, `state`. No `scope` parameter.
- **Callback** (`GET /auth/lichess/callback`, public). Check `state` against the cookie. POST `{LICHESS_URL}/api/token` with the code and verifier, no client secret. GET `/api/account` with the token. DELETE `/api/token` to revoke it (best effort). The token never reaches the database or a log.
- **Link.** `provider_user_id` is the Lichess `id`, lowercased. `username` is for display. An account with `disabled: true` fails sign-in. Find `linked_accounts` by (`lichess`, id). Found: reuse the user and update `username`. Not found: insert a `users` row, then `INSERT ... ON CONFLICT (provider, provider_user_id) DO NOTHING RETURNING`. If nothing comes back, another callback won the race: select its row and use its user. The spare `users` row rolls back with a savepoint.
- **Our session.** Token = `secrets.token_urlsafe(32)`. Store its SHA-256 in `auth_sessions`. Cookie `premove_session`: httpOnly, SameSite=Lax, path `/`, Max-Age 30 days, Secure from the `COOKIE_SECURE` setting. Redirect to `APP_URL`.
- **Any failure** (bad state, `error=access_denied`, Lichess 4xx, 5xx or network error) redirects to `{APP_URL}/?signin=failed`. No rows are written. The log names the error class only.
- **`require_user`** reads `premove_session`, hashes it and loads an unexpired row with its user. Missing, unknown or expired: 401. Renewal: when `expires_at` is less than 29 days away, push it to now + 30 days and re-send the cookie. So at most one write per day per session.
- **Sign-out** (`POST /auth/sign-out`, behind `require_user`): delete the row, clear the cookie, answer 303 to `APP_URL`. A plain HTML form posts to it, so no client JS. SameSite=Lax blocks cross-site posts.
- **Guest upload** (`POST /guest-upload`, behind `require_user`). Body: `client_id` (UUID made in the browser), `report` (JSON object, at most 64 KB) and `attempts` (at most 30). An attempt holds `epd`, `solution_uci`, `correct`, `hints_used` (0 to 3) and `time_ms` (0 or more). The report `username` must match the linked Lichess username, ignoring case, or 422. Before parsing, a `Content-Length` over 256 KB gets 413 and a missing one gets 411. `INSERT ... ON CONFLICT (user_id, client_id) DO NOTHING`. 201 when stored, 200 when it was there already. D5 turns stored attempts into `items` and `attempts` rows.
- **DB access.** The `create_app` lifespan builds one async engine on `app.state`. A new `get_db` dependency yields an `AsyncConnection` inside `engine.begin()`, so a request commits once at the end. Tests override `get_db` with the rolled-back `db` fixture.
- **Lichess HTTP.** A `get_lichess_client` dependency yields an `httpx.AsyncClient` with `base_url=LICHESS_URL`, a 10 s timeout and a Premove user agent (lesson: Lichess 404s some default agents). Tests swap in `httpx.MockTransport`.

## Steps (in order, with file paths)

### Part 1: `feat/lichess-oauth` (tables, cookie session, /me, sign-out)
1. `git checkout main && git pull`, then `git checkout -b feat/lichess-oauth`.
2. Tests first: `api/tests/test_schema_auth.py`, `api/tests/test_auth_sessions.py`, update `api/tests/test_auth.py` and `api/tests/test_migrations.py` (`TABLES` gains `auth_sessions`, `guest_uploads`). Run `uv run pytest -q --tb=short api/tests`. Expect the new tests to fail.
3. Models in `api/src/premove/db/models.py`:
   - `AuthSession` (`auth_sessions`): `id` uuidv7, `user_id` FK users CASCADE indexed, `token_hash` bytea unique with the 32-byte check, `expires_at`, `created_at`. Check `expires_at > created_at`.
   - `GuestUpload` (`guest_uploads`): `id` uuidv7, `user_id` FK users CASCADE, `client_id` uuid, `report` jsonb, `attempts` jsonb default `'[]'`, `created_at`. Unique (`user_id`, `client_id`). Checks: `jsonb_typeof(report) = 'object'`, `jsonb_typeof(attempts) = 'array'`.
4. Migration: `uv run alembic revision --autogenerate -m "auth sessions and guest uploads"`. Strip CR, then `uv run ruff format api/migrations` (lesson). Check `uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head`.
5. `api/src/premove/db/session.py`: `get_db`. `api/src/premove/main.py`: engine in lifespan, dispose on shutdown.
6. `api/src/premove/settings.py`: add `cookie_secure: bool = True` and `app_url: str = "http://127.0.0.1:3000"`. `.env.example`: `COOKIE_SECURE=false`, `APP_URL=http://127.0.0.1:3000`.
7. `api/src/premove/auth/sessions.py`: `hash_token`, `create_session`, `load_session`, `delete_session`, `set_session_cookie`, `clear_session_cookie`. Constants `SESSION_COOKIE`, `SESSION_DAYS = 30`.
8. `api/src/premove/auth/dependencies.py`: `require_user` reads the cookie and returns a `CurrentUser` (id, display name, Lichess username). Remove `HTTPBearer`.
9. `api/src/premove/auth/router.py`: `GET /me`, `POST /auth/sign-out`. Add to `MODULE_ROUTERS`.
10. Run `uv run pytest -q --tb=short`, `uv run mypy`, `uv run ruff check . && uv run ruff format --check .`. Regenerate the client: `uv run python -m premove.openapi_export packages/api-client/openapi.json` then `npm run generate -w @premove/api-client`.
11. Docs step for part 1 (see Docs). Commit, push, open PR "Session D1 part 1".

### Part 2: `feat/lichess-oauth-flow` (OAuth start and callback)
12. `git checkout -b feat/lichess-oauth-flow` from part 1.
13. Move `httpx` from the dev group into `api/pyproject.toml` dependencies. `uv lock`, `uv sync`. Same version, already in `uv.lock`.
14. Tests first: `api/tests/test_oauth.py` with `httpx.MockTransport`. Expect failures.
15. Settings: `lichess_url: str = "https://lichess.org"`, `lichess_client_id: str = "premove"`. `.env.example`: `LICHESS_URL=https://lichess.org`, `LICHESS_CLIENT_ID=premove-local`.
16. `api/src/premove/auth/pkce.py`: `make_verifier`, `challenge_s256`, `make_state`.
17. `api/src/premove/auth/lichess.py`: `get_lichess_client`, `exchange_code`, `read_account`, `revoke_token`, `LichessError`.
18. `api/src/premove/auth/oauth.py`: public router with `GET /auth/lichess/start` and `GET /auth/lichess/callback`, and `link_account`. `main.py` includes it next to `health_router`. `test_auth.py` `PUBLIC_PATHS` gains both paths.
19. Run the part 1 checks again. Regenerate the client. Docs step. Commit, push, open PR "Session D1 part 2".

### Part 3: `feat/lichess-oauth-web` (guest upload, web, Playwright)
20. `git checkout -b feat/lichess-oauth-web` from part 2.
21. Tests first: `api/tests/test_guest_upload.py`, `web/lib/auth/me.test.ts`, `web/e2e/sign-in.spec.ts`.
22. `api/src/premove/profile/router.py`: `POST /guest-upload` with Pydantic models `GuestUploadIn`, `GuestAttempt`. Add to `MODULE_ROUTERS`.
23. `web/next.config.ts`: `rewrites()` maps `/api/:path*` to `${API_URL ?? "http://127.0.0.1:8000"}/:path*`. Rewrites are fixed at build time. So `web/Dockerfile` gets `ARG API_URL=http://api:8000` in the build stage.
24. `web/lib/auth/me.ts`: `getMe(baseUrl, cookie, fetch?)` returns the user, `"signed-out"` or `"unreachable"`. Never throws, like `getApiHealth`.
25. `web/app/page.tsx`: inside `Suspense`, read `cookies()` and call `getMe`. Show the sign-in link (`/api/auth/lichess/start`), or "Signed in as <name>" and a sign-out form (POST `/api/auth/sign-out`). Show "Sign-in failed. Try again." for `?signin=failed` (read inside Suspense, lesson).
26. `web/e2e/fake-lichess.mjs`: a `node:http` server on 127.0.0.1:8090. `/oauth` redirects back with a code and the state. `/api/token` checks the verifier against the challenge. `/api/account` returns `FakeUser`. `DELETE /api/token` returns 204.
27. `web/playwright.config.ts`: add the fake server as a web server. Pass `LICHESS_URL=http://127.0.0.1:8090`, `APP_URL=http://127.0.0.1:3000`, `COOKIE_SECURE=false` to the API server through `env`. `.github/workflows/ci.yml` e2e job: no change needed beyond those (the config sets them).
28. Run `uv run pytest -q --tb=short`, `npm run lint -w @premove/web`, `npm run typecheck -w @premove/web`, `npm test -w @premove/web`, `npm run format:check -w @premove/web`, `npm run build -w @premove/web`, `npm run e2e -w @premove/web`.
29. Manual check by Shrish: a real sign-in against lichess.org on the local stack. It confirms no app registration is needed.
30. Docs step. Commit, push, open PR "Session D1 part 3". Confirm CI green on all three PRs. Run /handoff.

## Files to create or change
- Create: `api/src/premove/db/session.py`, `api/src/premove/auth/{sessions,router,pkce,lichess,oauth}.py`, `api/src/premove/profile/router.py`, one migration in `api/migrations/versions/`.
- Create tests: `api/tests/{test_schema_auth,test_auth_sessions,test_oauth,test_guest_upload}.py`, `web/lib/auth/me.test.ts`, `web/e2e/sign-in.spec.ts`, `web/e2e/fake-lichess.mjs`.
- Create: `web/lib/auth/me.ts`.
- Change: `api/src/premove/{main,settings}.py`, `api/src/premove/auth/dependencies.py`, `api/src/premove/db/models.py`, `api/pyproject.toml`, `uv.lock`, `api/tests/{test_auth,test_migrations,conftest}.py`, `.env.example`.
- Change: `web/next.config.ts`, `web/app/page.tsx`, `web/playwright.config.ts`, `web/Dockerfile`, `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts`.
- Estimated size: part 1 about 400 lines, part 2 about 380, part 3 about 400.

## Tests (written first)
- `test_schema_auth.py`: hash must be 32 bytes. `expires_at` after `created_at`. Deleting a user deletes its sessions and uploads. `(user_id, client_id)` is unique. `report` must be an object.
- `test_auth_sessions.py`: the DB keeps the hash, not the raw token. Valid cookie gives `/me` 200 with the username. No cookie, unknown token, expired session: 401. An old session gets a new `expires_at` and a fresh cookie. A fresh one gets no write. Sign-out deletes the row, clears the cookie, then `/me` is 401. Cookie flags: HttpOnly, SameSite=Lax, Secure follows the setting.
- `test_auth.py`: every route needs auth except `/healthz`, `/auth/lichess/start`, `/auth/lichess/callback`. 401 tests switch from bearer to cookie.
- `test_oauth.py`: start redirects to `/oauth` with S256 challenge of the cookie's verifier, a state and no `scope`. Callback: token request carries the verifier and no client secret. Account is read and the token is revoked. A user and linked account are created. Session cookie is set. 302 to `APP_URL`. A second sign-in reuses the user and updates the username. State mismatch, missing cookie, `error=access_denied`, Lichess 400, 500 and network error each redirect to `?signin=failed` and write no rows. The Lichess token appears in no stored row. A failed revoke still signs in. The oauth cookie has httpOnly, SameSite=Lax, path `/`, Max-Age 600 and Secure per setting. The callback clears it on success and on failure. `link_account` run twice for a new id gives one user. A disabled account fails with no rows. No log record during a full callback holds the code, the verifier or the token (`caplog`).
- `test_guest_upload.py`: first post 201, repeat 200, one row. Username mismatch 422. Report over 64 KB 422. 31 attempts 422. `hints_used` 4 422. No cookie 401. `Content-Length` over 256 KB 413. Missing `Content-Length` 411.
- `me.test.ts`: maps 200, 401 and a network error to user, `"signed-out"` and `"unreachable"`. Sends the cookie header.
- `sign-in.spec.ts`: open `/`, click "Sign in with Lichess", see "Signed in as FakeUser", click "Sign out", see "Sign in with Lichess".

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short`: all pass, no skips added.
- `uv run mypy`: no errors. `uv run ruff check . && uv run ruff format --check .`: clean.
- `uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head`: no errors.
- `npm run lint -w @premove/web`, `npm run typecheck -w @premove/web`, `npm test -w @premove/web`, `npm run format:check -w @premove/web`: pass.
- `npm run build -w @premove/web && npm run e2e -w @premove/web`: all specs pass, including `sign-in.spec.ts`.
- CI green on all three PRs. The `web` job finds no `openapi.json` drift.
- Manual: Shrish signs in with a real Lichess account locally and sees his username.

## Docs
- `docs/reference/schema-v1.md`: `auth_sessions` and `guest_uploads`.
- `ARCHITECTURE.md`: `auth` and `profile` module status, public paths, the `/api` rewrite, a "Sign-in" data flow.
- `api/README.md`: sign-in settings and the local manual check.
- `docs/reference/glossary.md`: "auth session", "guest upload", "client id".
- `docs/product/phase-d-decisions.md`: one "D1 done" line.
- `docs/process/issues-log.md`: under the placeholder-credentials item, the production line for `COOKIE_SECURE`, `APP_URL`, `LICHESS_CLIENT_ID` and the `__Host-` prefix (review change 5).
- `docs/process/session-log.md` and `HANDOFF.md` through /handoff.
- Docstrings on every new public function (Google style).

## Decisions for Shrish
1. **How the web app reaches the API.** Option A: Next.js rewrites `/api/*` to the API, so one origin and no CORS. Option B: the browser calls an `api.` subdomain with CORS and a shared-domain cookie. Recommend A. It keeps the cookie host-only, needs no CORS and matches the current server-side calls.
2. **Guest upload scope in D1.** Option A: the endpoint and its table now, the browser call in D5 (the first session exists only then). Option B: also add the browser call for the report now. Recommend A. D1 stays inside its row, and the upload happens once with both parts.
3. **Lichess token after sign-in.** Option A: revoke it with `DELETE /api/token` right after reading the account. Option B: only drop it. Recommend A. It costs one call and leaves no live token anywhere.
4. **Split.** Three stacked PRs, each about 400 lines (CLAUDE.md split rule). Recommend yes.

## Risks and things out of scope
- Rewrites are fixed at build. A wrong `API_URL` at build breaks sign-in. The Dockerfile arg and CI env cover it.
- Next must pass `Set-Cookie` and 302s through the rewrite. The Playwright test proves it.
- Lichess may block the httpx user agent. The client sends a Premove agent. The manual check confirms.
- If Lichess needs app registration after all, the manual check fails. Then Shrish registers the client id, a settings change only.
- Out of scope: expired-session cleanup job (D3 adds the scheduler), the browser upload call (D5), styling (later restyle), capacity mode on signup (D8), email and magic links.

## New dependencies, services or top-level folders
- `httpx` moves from the dev group to `api` runtime dependencies. Reason: the callback calls Lichess from the API. License BSD-3-Clause. Already in `uv.lock` and used by tests. No version change.
- No new service. The fake Lichess is a test-only `node:http` script, no new package.
- No new top-level folder.

## Review (Cowork, 2026-10-22)

Verdict: approved with changes. The flow is right: PKCE with no secret and no scope, the Lichess token revoked and never stored, our own hashed session token, fixed redirect targets, one origin through the rewrite. The fake Lichess server makes the e2e test real.

### Required changes
1. OAuth cookie flags. `premove_oauth` must be httpOnly, SameSite=Lax (not Strict, or the browser drops it on the redirect back from lichess.org), path `/`, Max-Age 600, Secure from `COOKIE_SECURE`. The callback clears it on every outcome, success or failure, so a state is used once. Add both to `test_oauth.py`.
2. Race on first sign-in. Two callbacks for the same new Lichess account can both miss the select and both insert. Use `INSERT ... ON CONFLICT (provider, provider_user_id) DO NOTHING RETURNING`, then select the row if nothing came back. One test runs `link_account` twice for a new id and gets one user.
3. Body size limit on guest upload. Pydantic checks the 64 KB report only after the whole body is read. Reject a request whose `Content-Length` is over 256 KB with 413 before parsing, and reject a missing `Content-Length` with 411. Add both to `test_guest_upload.py`.
4. Lichess account checks. Use the account `id` (lowercase) as `provider_user_id` and `username` for display, as planned. If the account JSON has `disabled: true`, redirect to `?signin=failed` and write no rows. One test.
5. Production checklist. `COOKIE_SECURE` defaults to true in code but is false in `.env.example`, and `.env` is a copy until production. Add one line to the issues log under the existing placeholder-credentials item: "Before production: `COOKIE_SECURE=true`, real `APP_URL`, real `LICHESS_CLIENT_ID`. Consider the `__Host-` cookie prefix." Phase F picks it up.
6. Log hygiene. A test asserts that no log record during a full callback contains the code, the verifier or the Lichess token. Use `caplog` with the mocked transport.

### Decisions (all accepted as recommended)
1. Next.js rewrites `/api/*` to the API. One origin, no CORS.
2. Guest upload: the endpoint and table now, the browser call in D5.
3. Revoke the Lichess token right after reading the account.
4. Three stacked PRs.

### Notes, no action
- Sign-out relies on SameSite=Lax against cross-site posts. That is enough for a plain form today. An Origin header check can come with Phase F security checks.
- Step 29 (real sign-in on lichess.org) is the check that confirms no app registration is needed. Shrish runs it before part 2 merges, not before review.
