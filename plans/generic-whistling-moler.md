# Plan: API skeleton

- Status: in progress (approved by Shrish 2026-10-20)
- Session: 2
- Task: FastAPI app, settings, module folders, `/healthz`, deny-by-default auth dependency, pytest, mypy
- Branch: feat/api-skeleton (from main at c072cdb)
- Date: 2026-10-20

## Context
- Session 1 merged as c072cdb. `api/` holds only an empty `pyproject.toml`.
- Scope is docs/phase-b-decisions.md Session plan row 2.
- Row 2 "Done means": `pytest -q` passes. A protected route returns 401 without a token. `/healthz` returns 503 when Postgres is down.
- Cowork left uncommitted edits in HANDOFF.md, docs/issues-log.md and docs/review-checklist.md. They go in the first commit on this branch.
- docs/issues-log.md says Session 2 adds ruff, mypy and pytest as dev dependencies.
- Postgres does not run locally yet. Compose arrives in Session 4. So tests must not need a live Postgres.

## Goal
- An importable `premove` package in `api/` with an app factory and a runnable `premove.main:app`.
- Settings read from `.env` with pydantic-settings.
- Empty module folders that match the modular monolith in docs/architecture-stack-and-costs.md.
- `GET /healthz` returns 200 when Postgres answers and 503 when it does not.
- Every route except `/healthz` needs auth. A test fails if someone adds an unprotected route.
- CI runs mypy and pytest on every push.

## Steps (in order, with file paths)
1. `git switch -c feat/api-skeleton`. The three Cowork edits come along in the working tree.
   Commit them: "docs: apply Cowork notes from Session 1 review".
2. Make `premove-api` an installable package with a src layout (`api/pyproject.toml`):
   - `[build-system]`: `uv_build` pinned to the installed uv minor (check `uv --version`, today 0.13.x).
   - `[tool.uv.build-backend] module-name = "premove"`. Code lives in `api/src/premove/`.
3. Add runtime dependencies: `uv add --package premove-api fastapi uvicorn pydantic-settings asyncpg`.
4. Add dev dependencies to the workspace root: `uv add --dev premove-api pytest httpx mypy ruff==0.17.1`.
   - The root `dev` group lists `premove-api` with `[tool.uv.sources] premove-api = { workspace = true }`. So a plain `uv sync` installs the app and the tools.
   - ruff 0.17.1 matches the pre-commit hook, so `uv run ruff` and the hook agree.
5. Tool config in root `pyproject.toml`:
   - `[tool.mypy]`: `strict = true`, `plugins = ["pydantic.mypy"]`, `files = ["api/src", "api/tests"]`.
   - One override: `module = "asyncpg"`, `ignore_missing_imports = true` (asyncpg ships no type hints).
   - `[tool.pytest.ini_options]`: `testpaths = ["api/tests"]`.
6. Write tests first (they fail until step 7):
   - `api/tests/conftest.py`: fixture that builds the app and overrides `get_settings` with a test DSN. Fixture `client` returns a `TestClient`.
   - `api/tests/test_health.py` and `api/tests/test_auth.py` (cases listed under Tests).
   - Run `uv run pytest -q --tb=short`. Expect import errors or failures.
7. Write the app in `api/src/premove/`:
   - `__init__.py`: empty.
   - `settings.py`: `Settings(BaseSettings)` with `database_url: PostgresDsn` and `healthz_timeout_s: float = 2.0`. Reads `.env`, ignores extra keys. `get_settings()` is cached and used as a FastAPI dependency, so tests can replace it.
   - `auth/dependencies.py`: `require_user`. It reads the `Authorization: Bearer` header with `HTTPBearer(auto_error=False)`. Missing header gives 401 "Not authenticated". Any token gives 401 "Invalid token". Both set `WWW-Authenticate: Bearer`. No token is valid until sign-in ships (Decision 2).
   - `health/router.py`: `GET /healthz`. Opens one asyncpg connection with the settings timeout and runs `SELECT 1`. Success gives 200 `{"status": "ok", "postgres": "up"}`. Connection error, Postgres error or timeout gives 503 `{"status": "unavailable", "postgres": "down"}`. Logs the error class name only, never the DSN.
   - `main.py`: `create_app()`. It includes the health router as public. It builds `protected = APIRouter(dependencies=[Depends(require_user)])` and includes it. Later module routers attach to `protected`, so they need auth by default. `app = create_app()` at module level for uvicorn.
   - Empty module packages with a one-line docstring: `auth/`, `importer/`, `profile/`, `planner/`, `sessions/`, `coach/`, `health/`. `import` is a Python keyword, so the import module is `importer` (Decision 3).
8. Run `uv run pytest -q --tb=short` until green. Run `uv run mypy` until clean. Run `uv run ruff check` and `uv run ruff format --check`.
9. Manual check with Postgres not running: `uv run uvicorn premove.main:app` from the repo root (needs a local `.env` copied from `.env.example`). Then `curl.exe -i http://127.0.0.1:8000/healthz` prints `503`. Stop the server.
10. Commit: "feat(api): add FastAPI app, settings, healthz and auth dependency".
11. Add a `python` job to `.github/workflows/ci.yml`:
    - `ubuntu-24.04`, `actions/checkout@v7`, `astral-sh/setup-uv@v7` with `enable-cache: true`.
    - `uv sync --locked`, then `uv run mypy`, then `uv run pytest -q --tb=short`.
    - No Postgres service container yet. Session 5 adds it with migrations.
12. `pre-commit run --all-files`. Commit: "ci: run mypy and pytest". Shrish pushes with `! git push -u origin feat/api-skeleton`. Watch with `gh run watch`.
13. Shrish opens the PR. Cowork reviews the diff. /handoff on the branch before merge.

## Files to create or change
- Change: `pyproject.toml` (dev group, sources, mypy, pytest), `api/pyproject.toml` (build system, deps), `uv.lock`
- Change: `.github/workflows/ci.yml` (new `python` job)
- Change (Cowork edits, commit only): `HANDOFF.md`, `docs/issues-log.md`, `docs/review-checklist.md`
- Create: `api/src/premove/__init__.py`, `main.py`, `settings.py`
- Create: `api/src/premove/auth/__init__.py`, `auth/dependencies.py`, `health/__init__.py`, `health/router.py`
- Create: `api/src/premove/{importer,profile,planner,sessions,coach}/__init__.py`
- Create: `api/tests/conftest.py`, `api/tests/test_health.py`, `api/tests/test_auth.py`
- Estimate: about 250 hand-written lines plus the `uv.lock` diff

## Tests (written first for chess logic)
No chess logic this session. These tests are still written before the code.
- `test_health.py`
  - `test_healthz_ok_when_postgres_answers`: override the probe dependency with one that succeeds. Expect 200 and `postgres: up`.
  - `test_healthz_503_when_postgres_down`: real probe against `postgresql://u:p@127.0.0.1:1/x` (nothing listens on port 1). Expect 503 and `postgres: down`.
  - `test_healthz_needs_no_token`: no header, still not 401.
- `test_auth.py`
  - `test_protected_route_401_without_token`: the test adds a route on a router with `require_user`. No header gives 401 and `WWW-Authenticate: Bearer`.
  - `test_protected_route_401_with_any_token`: `Authorization: Bearer abc` gives 401.
  - `test_every_route_requires_auth_except_public`: walks every `APIRoute` in `create_app()` and its dependency tree. Every path outside `{"/healthz"}` must depend on `require_user`. This makes "deny by default" a test, not a habit.

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short` prints 6 passed, 0 skipped.
- `uv run mypy` prints "Success: no issues found".
- `uv run ruff check` and `uv run ruff format --check` exit 0.
- `pre-commit run --all-files` prints Passed or Skipped for every hook.
- `uv lock --check` exits 0.
- With Postgres down, `curl.exe -i http://127.0.0.1:8000/healthz` shows `HTTP/1.1 503`.
- `gh run list --branch feat/api-skeleton -L 1` shows `completed success` with jobs `secrets`, `lint` and `python`.
- `git log --format=%B main..feat/api-skeleton` has no Co-Authored-By or "Generated with" lines.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Postgres driver for the health check (and later SQLAlchemy).
   - Options: asyncpg (Apache-2.0) or psycopg 3 (LGPL-3.0).
   - Recommendation: asyncpg. psycopg's async mode refuses the default Windows event loop. api runs natively on Windows, so psycopg would break local dev. asyncpg works there and is the common SQLAlchemy async driver.
   - Cost: asyncpg has no type hints, so mypy skips it through one override.
2. What `require_user` accepts this session.
   - Options: reject every request now, or add a temporary signed test token.
   - Recommendation: reject every request. No sign-in exists yet, so no token can be valid. A test token is code for a later need. The magic link session replaces the body of `require_user` and nothing else.
   - It reads a Bearer header for now. Cookie vs header is decided in the sign-in session.
3. Name of the import module.
   - `import` is a Python keyword. Options: `importer`, `ingest`, `game_import`.
   - Recommendation: `importer`. Closest to the doc name "import".
4. Postgres in CI this session.
   - Options: add a postgres:18 service container now, or in Session 5.
   - Recommendation: Session 5. This session's tests need no live Postgres. Adding it now costs CI minutes with no test that uses it.

## Risks and things out of scope
- Risk: on Windows a connect to a closed local port can take about 2 seconds. The 2 second timeout still reports "down". The test may take 2 seconds.
- Risk: `/docs`, `/redoc` and `/openapi.json` stay public. They are Starlette routes, not `APIRoute`, so the walk test skips them. Hiding them in production belongs to deploy hardening.
- Risk: `DATABASE_URL` uses `postgresql://`. asyncpg accepts it. SQLAlchemy needs `postgresql+asyncpg://` in Session 5.
- Risk: `uv add --dev` on a virtual workspace root may need the group written by hand. If so, edit `pyproject.toml` and run `uv lock`.
- Out of scope: Valkey check in `/healthz` (Session 3), Taskiq (Session 3), Compose and Dockerfiles (Session 4), SQLAlchemy and Alembic (Session 5), sign-in, CORS, Sentry, structured logging, CI path filters (Session 7).

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
Runtime (`premove-api`):
- fastapi (MIT): the API framework named in Fixed decisions.
- uvicorn (BSD-3): ASGI server that runs the app. FastAPI has no built-in server. Plain package, no `[standard]` extras.
- pydantic-settings (MIT): reads `.env` into typed settings. Pydantic split it out of the core package.
- asyncpg (Apache-2.0): async Postgres driver for `/healthz`. See Decision 1.

Dev (workspace root `dev` group):
- pytest (MIT): named in phase-b-decisions.md.
- httpx (BSD-3): FastAPI's `TestClient` needs it.
- mypy (MIT): named in phase-b-decisions.md. The Pydantic plugin ships with pydantic.
- ruff (MIT): already the pre-commit linter. Installing it in `.venv` closes the Session 1 issue.
- pytest-asyncio is not added. `TestClient` runs async routes from sync tests. Add it when a test needs it.

Build:
- uv_build (MIT or Apache-2.0): uv's own build backend. Needed so the workspace installs `premove` as a package.

Services and top-level folders: None. `api/src/` and `api/tests/` sit inside the existing `api/` folder.

## Review (Cowork, 2026-10-20, after the fact)
- Verdict: approve with changes. Note: this plan was built before Cowork reviewed it. The code matches the plan.
- Checklist: scope, fixed decisions, licenses, security, tests-first and size pass. No trailers on the 3 commits.

Required changes:
1. `main.py`: FastAPI copies a router's routes at `include_router` time. Routes added to `protected` after `app.include_router(protected)` never reach the app. Make the order explicit: a `MODULE_ROUTERS: list[APIRouter] = []` list, each included into `protected`, then `app.include_router(protected)` last. Fix the comment to say this.
2. `test_auth.py`: add a test that builds the app with a sample router in `MODULE_ROUTERS` and checks its route returns 401 without a token. Today the walk test passes only because no module routes exist.

Notes (no change needed):
- asyncpg over psycopg is the right call for native Windows dev. Accept all four Decisions as recommended.
- `/docs` and `/openapi.json` stay public until deploy hardening. Log it in docs/issues-log.md as open for Session 7.
- Run the manual `/healthz` 503 check (step 9) and record the result in HANDOFF.md.
