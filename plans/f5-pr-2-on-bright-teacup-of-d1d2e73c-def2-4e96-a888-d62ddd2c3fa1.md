# Plan: F5 PR 2, production limits

- Status: done (PR #125, CI green)
- Session: F5 PR 2 (Phase F)
- Task: healthz cache, pool sizes, connection budget, processes per core, rate-limit table and per-user limit
- Branch: `feat/prod-limits` from main (PR 1 #124 merged as 460f04e)
- Date: 2026-12-02
- Parent plan: `plans/phase-f-session-f5-breezy-wozniak-of-b022b074-7d36-4179-8568-2afd79ca8274.md`, "PR 2" section and its Cowork Review notes

## Context
- PR 1 (#124) shipped the config check, docs routes, `__Host-` cookies and the access-log filter.
- PR 2 closes the rest of the F5 row: healthz, pool sizes, processes per core, rate limits.
- Issues it closes: Oct 20 Session 2 (`/healthz` opens a connection per request). Oct 21 Cowork scaling review (no pool size, one process). Phase F decision "Rate limits reviewed per endpoint".
- Decision 2 is settled: option A, 120 requests per minute per user, in the API through Valkey.
- Cowork notes to carry: list the public OAuth routes in `rate-limits.md` with a Cloudflare rule on `/api/auth/*` for F8. Write that the fixed window allows up to 240 across a window edge. Cloudflare logs keep the OAuth code (already noted in the issues log for F9).

## Goal
- `/healthz` checks Postgres at most once per `healthz_cache_s` (5 s) per process. Parallel calls share one check.
- API and worker engines use `db_pool_size=5` and `db_max_overflow=5`. `connection-budget.md` shows the total stays far under 100.
- The API image reads `WEB_CONCURRENCY` for its process count. Default 1. F8 sets 2.
- Every signed-in route counts requests per user per minute. Above 120 the API answers 429 with `Retry-After`. A Valkey outage lets requests through with a warning.
- `rate-limits.md` lists all 24 routes with their limits.

## Steps (in order, with file paths)
1. `git switch main && git pull`, then `git switch -c feat/prod-limits`.
2. Tests first: `api/tests/test_health.py`.
   - Unit tests on `HealthCache` with a fake clock and a counting check function:
     - Two calls inside the window run the check once.
     - A call after the window runs it again.
     - Three calls through `asyncio.gather` run it once (the lock).
     - A `False` result is cached too, so a down database is not hammered.
   - Keep the three existing route tests. They override `postgres_is_up`, which stays the dependency.
3. `api/src/premove/health/router.py`:
   - Move the asyncpg probe into `check_postgres(url, timeout_s) -> bool`. Same body, same class-name-only log.
   - `HealthCache`: `asyncio.Lock`, last result, last time, a `clock` argument (default `time.monotonic`). `async def get(ttl_s, check) -> bool`. Inside the lock it reruns `check` only when the result is older than `ttl_s`.
   - `postgres_is_up(request, settings)` reads `request.app.state.health_cache` and calls `get(settings.healthz_cache_s, ...)`.
   - Why the lock: without it, a burst of parallel requests all see a stale result and each open a connection.
4. `api/src/premove/main.py`: `create_app` sets `app.state.health_cache = HealthCache()`. Not in lifespan, so it needs no settings.
5. `api/src/premove/settings.py`: `healthz_cache_s: float = 5.0`, `db_pool_size: int = 5`, `db_max_overflow: int = 5`, `rate_limit_per_minute: int = 120`. Each with a docstring line. No `.env.example` entry: defaults fit every mode.
6. Tests first, then pool options:
   - `api/src/premove/db/engine.py`: `engine_options(settings) -> dict` returns `pool_size` and `max_overflow`.
   - `main.py` lifespan and `workers/src/premove_workers/tasks.py` pass `**engine_options(get_settings())` to `create_async_engine`.
   - Tests in new `api/tests/test_pool_settings.py`:
     - `engine_options` returns the values of custom settings.
     - Lifespan: set `DB_POOL_SIZE=3` with monkeypatch, clear `get_settings`, open `TestClient(app)`, assert `app.state.db_engine.pool.size() == 3`.
7. `api/Dockerfile`: `ENV WEB_CONCURRENCY=1` with a comment. Uvicorn reads it as `--workers`. F8's prod Compose sets 2 for the 2 OCPUs. No code change.
8. Tests first: `api/tests/test_rate_limit.py`.
   - `MemoryRateLimiter` in `conftest.py`, installed by the `app` fixture through `get_rate_limiter`, like `MemoryTodayCache`. Every route test stays off Valkey.
   - Route tests with a signed-in user (existing session helper) on a cheap route such as `GET /concepts` or `GET /me`:
     - Request 120 passes. Request 121 answers 429 with a `Retry-After` header between 1 and 60.
     - Another user still passes.
     - `/healthz` and the OAuth start route are never counted.
   - Unit tests on `ValkeyRateLimiter` with a fake client that raises `RedisError`: `hit` returns None and logs a warning. The dependency lets the request through.
   - Key test: `rate_key(user_id, now)` is `rl:{user_id}:{epoch minute}`.
9. `api/src/premove/auth/rate_limit.py`:
   - `RateLimiter` Protocol with `async def hit(user_id) -> int | None` (count this minute, None on error).
   - `ValkeyRateLimiter`: one pipeline with `INCR key` and `EXPIRE key 60`. Errors log and return None.
   - `connect(url)` reuses the short-timeout client settings from `sessions/cache.py` (0.5 s, no retry). To share them, extract the client builder there into `valkey_client(url)` and call it from both.
   - `get_rate_limiter(request)` reads `app.state.rate_limiter`. `RateLimiterDep`.
   - `rate_limit(user: CurrentUser, limiter, settings)`: over the limit raises `HTTPException(429, headers={"Retry-After": seconds to the next minute})`.
   - FastAPI caches `require_user` per request, so the session lookup still runs once.
10. `main.py`: the lifespan builds `app.state.rate_limiter = rate_limit.connect(...)` and closes it. `protected = APIRouter(dependencies=[Depends(require_user), Depends(rate_limit)])`.
11. Docs:
    - New `docs/reference/connection-budget.md`. Table: API 2 processes x (5 + 5) = 20. Worker 2 processes x (5 + 5) = 20. Healthz 1 per API process = 2. Scheduler 0. Alembic 1. psql 1. Puzzle loader 1 (NullPool, run by hand). Total 45 of the Postgres default 100. Rule: recheck when a count changes.
    - New `docs/reference/rate-limits.md`. One row per route (24) with auth, limit and source. Existing limits: import 5-minute cooldown, coach daily budgets, `LimitedBodyRoute` body caps. Section on the per-user limit: 120 per fixed minute, so up to 240 across a window edge. It caps runaway clients, not a hard ceiling. It fails open. Section on public routes: `/healthz` (cached check), `/auth/lichess/start`, `/auth/lichess/callback`. F8 adds one Cloudflare rate rule on `/api/auth/*` only, set generously, because a shared campus IP must not lock out sign-in.
    - `docs/reference/environment.md`: `WEB_CONCURRENCY` row and the four new optional settings.
    - `ARCHITECTURE.md`: health row mentions the cache. Auth row mentions the per-user limit. Add the two reference docs to `docs/README.md`.
    - `docs/reference/glossary.md`: "connection budget" and "per-user rate limit" if missing.
12. Checks under Done means. Small commits: healthz cache, pool options, rate limit, docs.
13. Push `feat/prod-limits`, open the PR, confirm CI is green, run /handoff. /handoff updates the issues log lines: Oct 20 Session 2 (healthz), Oct 21 scaling review (pool, processes), Phase F rate-limit review.

## Files to create or change
- Create: `api/src/premove/auth/rate_limit.py`, `api/tests/test_rate_limit.py`, `api/tests/test_pool_settings.py`, `docs/reference/connection-budget.md`, `docs/reference/rate-limits.md`.
- Change: `api/src/premove/health/router.py`, `api/src/premove/settings.py`, `api/src/premove/main.py`, `api/src/premove/db/engine.py`, `api/src/premove/sessions/cache.py` (client builder only), `workers/src/premove_workers/tasks.py`, `api/Dockerfile`, `api/tests/test_health.py`, `api/tests/conftest.py`, `docs/reference/environment.md`, `docs/README.md`, `ARCHITECTURE.md`, `docs/reference/glossary.md`.
- Size estimate: source about 130, tests about 170, docs about 110. About 410 lines.

## Tests (written first for chess logic)
- No chess logic. Each step still writes its tests first.
- New: healthz cache window, expiry, lock and cached failure (4). Pool options and lifespan engine (2). Rate limit 429 and `Retry-After`, per-user keys, public routes uncounted, fail-open, key format (5 or 6).
- Existing route tests keep passing because `conftest.py` installs the memory limiter.

## Done means (each check has a command and its expected result)
Run from the repo root. Background jobs need the temp-dir flags.
- `uv run pytest api/tests -q --tb=short -p no:cacheprovider --basetemp "$CLAUDE_JOB_DIR/tmp/pt"`: all non-DB tests pass. DB tests pass in CI.
- `uv run pytest workers/tests -q --tb=short -p no:cacheprovider --basetemp "$CLAUDE_JOB_DIR/tmp/pw"`: all pass.
- `uv run ruff check api workers && uv run ruff format --check api workers`: clean.
- `uv run mypy api/src api/tests workers/src workers/tests`: no errors.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json` then `git diff --exit-code packages/api-client`: no diff. The 429 is not declared per route, so the schema does not change. If it does, regenerate the client and commit it.
- `npm run format:check -w web` is not needed. No web files change.
- CI green on the PR.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Docstrings on every new class, function and setting.
- New `docs/reference/connection-budget.md` and `docs/reference/rate-limits.md`, linked from `docs/README.md`.
- `docs/reference/environment.md`, `ARCHITECTURE.md`, glossary.
- `docs/process/issues-log.md` status lines at /handoff.
- No ADR. Decision 2 is recorded in the parent plan's review.

## Decisions for Shrish (plain language: options, recommendation, why)
- Decision 2 is settled: option A, 120 per minute per user.
- 1. Does a down database stay cached for 5 s? Recommended: yes. A flood during an outage then opens one connection per 5 s, not one per request. The cost: `/status` shows "down" for up to 5 s after recovery.
- 2. Share the Valkey client builder? Recommended: extract `valkey_client(url)` from `sessions/cache.py` and reuse it. The rate limiter needs the same 0.5 s timeout and no retry. Copying it would let the two drift.

## Risks and things out of scope
- Every signed-in request adds one Valkey round trip (about 1 ms on the same VM). A Valkey outage adds up to 0.5 s per request, then fails open.
- The fixed window lets a client send up to 240 in two seconds across a minute edge. Accepted by Cowork. Documented.
- A session that legitimately bursts (fast puzzle answers) stays far below 120 per minute.
- `HealthCache` is per process. Two API processes check twice per window. Counted in the budget.
- Out of scope: prod Compose, `WEB_CONCURRENCY=2`, Valkey `--requirepass` and the Cloudflare rule (F8). Load test (F11). Logging of Cloudflare URLs (F9). Per-route limits beyond the existing ones.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. The rate limiter uses the existing redis-py client and Valkey.

## Review (Cowork, 2026-12-02)

Verdict: approved with one required change. Build after it is in the plan.

### Decisions for Shrish
- Decision 1: cache a down result for 5 s. Agreed. One connection per 5 s during an outage is the point of the cache.
- Decision 2: extract `valkey_client(url)` and share it. Agreed.

### Required change
1. Fail open fast. As written, a Valkey outage adds up to 0.5 s to every signed-in request, because each one waits for the timeout. That turns a Valkey outage into a slow site. Add a short breaker to `ValkeyRateLimiter`: after an error, skip the limiter for 30 s (monotonic clock), then try again. One warning per open, not per request. Tests: an error opens the breaker; calls inside 30 s make no Valkey call; a call after 30 s tries again.

### Notes, not blocking
- The lifespan pool test opens `TestClient(app)`, which runs the broker startup. Reuse the app fixture's broker override so the test needs no Valkey.
- Uvicorn reads `WEB_CONCURRENCY` as its default worker count, so the Dockerfile `ENV` is enough. Say so in the comment.
- `/healthz` stays uncounted and cached. Good: an uptime monitor in F9 cannot trip the limiter or the database.

### Folded in (2026-12-02)
- Shrish approves Decisions 1 and 2 as recommended.
- Required change added to step 9: `ValkeyRateLimiter` has a 30 s breaker. After an error it skips Valkey for 30 s on a monotonic clock (`clock` argument). It logs one warning per open.
- Step 8 adds three breaker tests: an error opens the breaker. Calls inside 30 s make no Valkey call. A call after 30 s tries Valkey again.
