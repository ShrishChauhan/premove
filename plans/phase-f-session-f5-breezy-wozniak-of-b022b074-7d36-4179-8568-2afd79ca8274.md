# Plan: F5 production hardening

- Status: in progress. PR 1 done (steps 1 to 16, PR #124, CI green). PR 2 not started
- Session: F5 (Phase F)
- Task: close the "before production" items in the issues log that need code: cookie, docs, healthz, logs, processes per core, rate limits
- Branch: `feat/prod-hardening` (PR 1, this session). `feat/prod-limits` (PR 2, next session, from main after PR 1 merges)
- Date: 2026-12-02

## Context
- `docs/product/phase-f-decisions.md` F5 row: "Cookie, docs, healthz, logs, processes per core, rate limits". Exit check: "Tests and a prod-config check pass".
- Open issues-log items this closes:
  - Oct 22, D1: Uvicorn's access log writes the OAuth callback URL with its code.
  - Oct 20, Session 4: startup check that rejects placeholder values in production.
  - Oct 22, D1: `COOKIE_SECURE=true`, real `APP_URL` and `LICHESS_CLIENT_ID`, the `__Host-` prefix.
  - Oct 20, Session 2: `/docs`, `/redoc`, `/openapi.json` are public. `/healthz` opens a new connection per request.
  - Oct 21, Cowork scaling review: no pool size set. One uvicorn process per container.
  - Nov 29, D6 part 2a: confirm production logs at INFO.
  - Phase F decisions: "Rate limits reviewed per endpoint".
- HANDOFF.md names F2 next. Shrish asked for F5 now. F5 touches no screens, so it does not block F2 to F4.

## Goal
- PR 1: the API refuses to start in production with placeholder or unsafe settings. A command checks the production config. Docs routes vanish in production. Cookies use the `__Host-` prefix when Secure. Access logs drop query strings. The API logs at INFO.
- PR 2: `/healthz` checks Postgres at most once per 5 s per process. Pool sizes are set and the connection budget is written down. The API runs one process per core. Rate limits are reviewed per endpoint, with a per-user limit if Shrish picks it.

## Size and split
- #120 to #122 ran about 420 source lines each. This task is about 700 lines of source, tests and docs, so it splits in two.
- PR 1 estimate: source about 150, tests about 210, docs about 25. About 385 lines.
- PR 2 estimate: source about 120, tests about 140, docs about 70. About 330 lines.
- PR 2 branches from main after PR 1 merges. No stacking.

## Steps (in order, with file paths)

### PR 1: `feat/prod-hardening` (this session)
1. `git switch main && git pull`, then `git switch -c feat/prod-hardening`.
2. Read the installed uvicorn access-log call (`uvicorn/protocols/http/h11_impl.py` and `httptools_impl.py`). Confirm the args are `(client_addr, method, full_path, http_version, status_code)`.
3. Tests first: `api/tests/test_settings_production.py`.
   - Local mode accepts every placeholder.
   - A valid production settings object passes.
   - Parametrized, one rule broken per case: `cookie_secure=False`, `app_url` on http, `lichess_url` on http, `lichess_client_id="premove-local"`, `changeme` in `database_url`, `valkey_url` without a password, `changeme` in either VAPID key or the subject.
   - The error message names the field and never contains its value (assert the password string is absent).
   - `get_settings()` raises with `APP_ENV=production` and placeholders (monkeypatch env, `get_settings.cache_clear()`).
4. `api/src/premove/settings.py`:
   - New base class `AppMode(BaseSettings)` with one field `app_env: Literal["local", "production"] = "local"`. Same `.env` config. `Settings` inherits from it.
   - `production_problems(settings) -> list[str]` returns the names of failed rules. Empty in local mode.
   - `ProductionConfigError(RuntimeError)`. `get_settings()` raises it when the list is not empty.
   - Why not a Pydantic validator: Pydantic errors print the whole input, which holds the database password.
   - Coach LLM keys stay allowed as placeholders. The LLM stays off unless the eval gate passes.
5. Tests first, then `api/src/premove/config_check.py`: `uv run python -m premove.config_check` applies the production rules whatever `APP_ENV` says (Decision 3). It prints "Production config OK", or one failed field name per line and exits 1. It reads `.env` like the API. F8's deploy script runs it before a restart. Test calls `main()` with a monkeypatched env and checks the exit code and output.
6. Tests first: `api/tests/test_production_mode.py`. Local: `/docs`, `/redoc`, `/openapi.json` answer 200. `APP_ENV=production`: all three answer 404. Also via the web rewrite these were public as `/api/docs`.
7. `api/src/premove/main.py`: `create_app` reads `AppMode().app_env`. In production it passes `docs_url=None, redoc_url=None, openapi_url=None`. `AppMode` has no required fields, so `openapi_export` still runs without a database. `app.openapi()` still builds the schema, so the client export does not change.
8. Tests first for cookies, in `api/tests/test_auth_sessions.py` and `api/tests/test_oauth.py`. With `cookie_secure=True` the Set-Cookie names start with `__Host-`, carry `Secure` and `Path=/`, and have no `Domain`. With `cookie_secure=False` the names are plain.
9. `api/src/premove/auth/sessions.py`, `auth/oauth.py`, `auth/dependencies.py`, `auth/router.py`:
   - `SESSION_COOKIE = "__Host-premove_session"`, `SESSION_COOKIE_LOCAL = "premove_session"`, `session_cookie_name(settings)`. Same pattern for `OAUTH_COOKIE`.
   - Why a name per mode: browsers reject `__Host-` cookies without `Secure`, and local dev runs on http.
   - Tests use `cookie_secure=True` (conftest), so most tests keep the `SESSION_COOKIE` constant. Only the local case at `test_auth_sessions.py:133` switches to the local name.
10. Tests first, then web: `web/lib/auth/session-cookie.ts` with `sessionCookieHeader(store)`. It returns `name=value` for `__Host-premove_session`, else for `premove_session`, else undefined. Test file `web/lib/auth/session-cookie.test.ts`. `web/app/page.tsx` and `web/app/setup/page.tsx` call it instead of their own `SESSION_COOKIE` constant.
11. Tests first: `api/tests/test_access_log.py`. A uvicorn-shaped record with `/auth/lichess/callback?code=x&state=y` logs the path without the query. A record with other args passes unchanged. Installing twice adds one filter.
12. `api/src/premove/access_log.py`: `StripQueryFilter(logging.Filter)` and `install()`, which adds it to the `uvicorn.access` logger once. `create_app` calls `install()`. Uvicorn configures logging before it imports the app, in each worker process too, so the filter survives.
13. `api/Dockerfile`: add `--log-level info` to the uvicorn CMD. The worker already runs `--log-level INFO`.
14. `.env.example`: `APP_ENV=local` with a one-line comment. `docs/reference/environment.md`: an `APP_ENV` row, the cookie prefix in the `COOKIE_SECURE` row, and the "Before production" list points at `python -m premove.config_check` instead of "Phase F adds a startup check".
15. Checks (step list under Done means). Commit in small commits: settings and check, docs routes, cookies, access log, docs.
16. Push `feat/prod-hardening`, open the PR, confirm CI is green, run /handoff.

### PR 2: `feat/prod-limits` (next session, from main after PR 1 merges)
1. Tests first in `api/tests/test_health.py`: two calls inside 5 s open one Postgres connection. A call after the window checks again. Parallel calls share one check.
2. `api/src/premove/health/router.py`: a `HealthCache` on `app.state` with a lock and the last result and time. New setting `healthz_cache_s: float = 5.0`. `postgres_is_up` stays the dependency, so the existing overrides keep working. Web `/status` stays public. Its cost is bounded by this cache.
3. Settings `db_pool_size: int = 5` and `db_max_overflow: int = 5`. `main.py` and `workers/src/premove_workers/tasks.py` pass them to `create_async_engine`. A test checks that the API engine gets them.
4. Processes per core: uvicorn reads `WEB_CONCURRENCY` for `--workers`. `api/Dockerfile` sets `ENV WEB_CONCURRENCY=1`. The F8 prod Compose sets 2 for the 2 OCPUs. No code change needed.
5. New `docs/reference/connection-budget.md`. API 2 processes x 10, worker 2 processes x 10, healthz 2, Alembic 1, psql 1. About 44 of the 100 Postgres default. Rule: recheck when any count changes.
6. New `docs/reference/rate-limits.md`: one row per endpoint (24 routes) with its current limit. Existing limits: import 5-minute cooldown, coach daily budgets, body caps on `LimitedBodyRoute` routes.
7. Rate limit code, per Decision 2 below. With option A: tests first in `api/tests/test_rate_limit.py`, then `api/src/premove/auth/rate_limit.py`, a dependency on the protected router after `require_user`. Valkey `INCR` plus `EXPIRE` on key `rl:{user_id}:{minute}`. 429 with `Retry-After`. Fails open with a warning when Valkey is down. Tests use an in-memory counter, like `MemoryTodayCache`.
8. Push, PR, CI green, /handoff. Update the issues log lines listed in Context.

## Files to create or change
- PR 1 create: `api/src/premove/config_check.py`, `api/src/premove/access_log.py`, `api/tests/test_settings_production.py`, `api/tests/test_production_mode.py`, `api/tests/test_access_log.py`, `web/lib/auth/session-cookie.ts`, `web/lib/auth/session-cookie.test.ts`.
- PR 1 change: `api/src/premove/settings.py`, `api/src/premove/main.py`, `api/src/premove/auth/sessions.py`, `api/src/premove/auth/oauth.py`, `api/src/premove/auth/dependencies.py`, `api/src/premove/auth/router.py`, `api/tests/test_auth_sessions.py`, `api/tests/test_oauth.py`, `web/app/page.tsx`, `web/app/setup/page.tsx`, `api/Dockerfile`, `.env.example`, `docs/reference/environment.md`.
- PR 2 create: `docs/reference/connection-budget.md`, `docs/reference/rate-limits.md`, and with option A `api/src/premove/auth/rate_limit.py` and `api/tests/test_rate_limit.py`.
- PR 2 change: `api/src/premove/health/router.py`, `api/src/premove/settings.py`, `api/src/premove/main.py`, `workers/src/premove_workers/tasks.py`, `api/Dockerfile`, `api/tests/test_health.py`, `ARCHITECTURE.md` if it lists modules.

## Tests (written first for chess logic)
- No chess logic. Tests still come first for each step, as listed.
- PR 1 new tests: production rules (about 12 cases), config_check exit codes, docs routes per mode, cookie names and attributes per mode, access-log filter, web cookie helper.
- PR 2 new tests: healthz cache window and lock, pool settings reach the engine, rate limit 429 and fail-open.

## Done means (each check has a command and its expected result)
Run from the repo root. Background jobs need the temp-dir flags.
- `uv run pytest api/tests -q --tb=short -p no:cacheprovider --basetemp "$CLAUDE_JOB_DIR/tmp/pt"`: all pass.
- `uv run ruff check api && uv run ruff format --check api`: clean.
- `uv run mypy api/src api/tests`: no errors.
- `npm run test -w web -- --run lib/auth` passes. `npm run typecheck -w web`, `npm run lint -w web`, `npm run format:check -w web`: clean.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json` then `git diff --exit-code packages/api-client`: no diff.
- Prod-config check, the F5 exit check: with the local `.env`, `uv run python -m premove.config_check` exits 1 and lists the placeholder fields by name, with no values (Decision 3). A test with valid production values prints "Production config OK" and exits 0.
- CI green on the PR.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Docstrings on every new function and module.
- `docs/reference/environment.md`: `APP_ENV`, cookie prefix, the config check command.
- PR 2: `docs/reference/connection-budget.md`, `docs/reference/rate-limits.md`.
- `docs/process/issues-log.md` status lines at each /handoff.
- No ADR. These follow decisions already in `phase-f-decisions.md`.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Split. Recommended: two PRs as above. PR 1 is config and cookies, PR 2 is load and limits. Each stays near 400 lines.
2. Rate limits (PR 2). Every route except `/healthz` and sign-in needs a session, so abuse needs a Lichess account.
   - A (recommended): one per-user limit in the API, 120 requests per minute, through Valkey. Fails open if Valkey is down. Plus the per-endpoint table. Why: cheap, one Valkey call per request, and it caps a runaway client or script.
   - B: no API code. The table only, plus one Cloudflare free-plan rate rule on `/api/*` by IP in F8. Why not: a shared campus IP (BITS hostel network) could hit an IP limit for everyone.
3. What `config_check` does in local mode. Recommended: it always checks the production rules, whatever `APP_ENV` says. Then Shrish can run it against the real `.env` before setting `APP_ENV=production`. The startup check in `get_settings()` stays production-only.
4. Valkey password rule. Recommended: production refuses a `VALKEY_URL` without a password now. F8 adds `--requirepass` to the prod Compose. Until then nothing runs with `APP_ENV=production`, so nothing breaks.

## Risks and things out of scope
- A renamed cookie signs out every user once. No production users exist yet, so no cost now.
- Next.js and the API must agree on the cookie name. The web helper reads both names, so a mode mismatch cannot break sign-in.
- If uvicorn changes its access-log args, the filter passes records unchanged. The test pins the shape so CI catches it.
- Out of scope: Compose prod profile, tunnel, Valkey `--requirepass` (F8). Real secrets and the Lichess live check (F11). Authorization tests (F7). Load test (F11). Sentry and log shipping (F9).
- Out of scope: the `eval_cache` trust issue (Oct 20, 5b) and the Groq terms (Nov 13, E7). Neither is F5.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. Rate limiting uses the existing Valkey client. No new package.

## Review (Cowork, 2026-12-02)

Verdict: approved. No required changes. Build PR 1.

### Decisions for Shrish
- Decision 1: two PRs. Agreed.
- Decision 2: A, a per-user limit of 120 per minute in the API. Agreed. An IP limit would hit the whole BITS hostel network at once.
- Decision 3: `config_check` always applies the production rules. Agreed. It lets Shrish test the real `.env` before the switch.
- Decision 4: refuse a Valkey URL without a password in production. Agreed.

### Notes, not blocking
- The public routes are `/healthz` and the two OAuth routes (main.py). The per-user limit cannot cover the OAuth start and callback, since no user exists yet. In PR 2, list them in `rate-limits.md` with a generous Cloudflare rule on `/api/auth/*` only, set in F8. That keeps shared IPs safe for every other route.
- `__Host-` needs `Path=/` on the OAuth state cookie too. The plan says so. Keep a test that asserts `Path=/` on both cookies, since a later change to a narrower path would silently break sign-in in production only.
- PR 2: the fixed one-minute window allows up to 240 requests across a window edge. That is fine for a runaway-client cap. Write it in `rate-limits.md` so nobody reads 120 as a hard ceiling.
- Cloudflare keeps its own request logs with full URLs, including the OAuth code. The code is single-use and short-lived, so accept it. Note it in the F9 logging work.
