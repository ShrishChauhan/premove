# Handoff

Current state for the next session. Overwritten at the end of every session. Keep under 40 lines.

## Last session
- Date: 2026-12-02
- Task: F5 production limits, PR 2 of 2. Plan `plans/f5-pr-2-on-bright-teacup-of-d1d2e73c-def2-4e96-a888-d62ddd2c3fa1.md`.
- Branch: feat/prod-limits. PR #125 open, CI green.
- Status: done. Waits for Cowork diff review and merge.

## Done
- `health/router.py`: `check_postgres()`, `HealthCache` (lock, monotonic clock, caches down too). `main.py` sets `app.state.health_cache`.
- `settings.py`: `healthz_cache_s`, `db_pool_size`, `db_max_overflow`, `rate_limit_per_minute`.
- `db/engine.py`: `engine_options()`. Used by `main.py` lifespan and `workers/.../tasks.py`.
- `api/Dockerfile`: `ENV WEB_CONCURRENCY=1`.
- `auth/rate_limit.py`: `ValkeyRateLimiter` (INCR+EXPIRE pipeline, 30 s breaker, one warning per open), `rate_key`, `retry_after`, `rate_limit` on the `protected` router.
- `sessions/cache.py`: `valkey_client(url)` shared by the today cache and the limiter.
- Tests: `test_health.py` (+4), `test_pool_settings.py` (2), `test_rate_limit.py` (9). `conftest.py` `MemoryRateLimiter`. `test_jobs.py` overrides `rate_limit`.
- Docs: `docs/reference/rate-limits.md`, `connection-budget.md`, `environment.md` optional settings, ARCHITECTURE.md, glossary, docs/README.md.

## In progress (exact stopping point)
- None.

## Decisions made
- Decisions 1 and 2 as recommended. Cowork's required breaker folded in (design-notes Dec 2).

## Open problems / failing tests
- No failing tests.
- Issues: docs/process/issues-log.md, 2026-12-02 F5 PR 2, 5 lines (size 610, stray docs/design commit undone, test_jobs.py unlisted, DB tests CI-only).
- `docs/design/chess-set/` and `Claude outputs/` stay untracked on disk. Not this task's files.

## Tests
- Touched tests: 29 passed. 7 errors are DB tests in `test_auth.py` and `test_today_cache.py`: Postgres down locally.
- Full local run: 294 API passed, 478 DB errors (connection refused only). Workers 5 passed.
- ruff, mypy: clean. API client export: no diff. CI on #125: all jobs green.

## Next step (first thing the next session does)
1. Shrish merges #125 with tools/merge-pr.ps1 after Cowork review.
2. /pickup F6 `feat/privacy` from main (docs/product/phase-f-decisions.md row F6).
