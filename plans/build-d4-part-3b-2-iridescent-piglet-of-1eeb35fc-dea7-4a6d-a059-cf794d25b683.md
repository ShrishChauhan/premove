# D4 part 3b-2: Valkey cache for GET /sessions/today, plus the stale-read index

- Status: done. Steps 1 to 14 finished. PR #82 open
- Branch: `feat/session-today-cache` from main (#81 merged as 1472ffe)
- Source plan: plans/d4-part-3b-feat-session-today-concurrent-spark-of-9e968b56-a568-458a-a58d-e3a164d8c1f4.md, steps 11 to 16, Cowork approved
- Date: 2026-11-24

## Context
3b-1 shipped `GET /sessions/today` with a read-time stale check. 3b-2 adds the day-long Valkey cache. The Cowork diff review of #81 added one item. `_read` in `sessions/today.py` checks `EXISTS (games of the user with analyzed_at > sessions.created_at)`. No index serves `analyzed_at`, so the check scans all of a user's games. Its cost grows with account age. A partial index fixes that.

## Steps
1. `git switch -c feat/session-today-cache` from up-to-date main.
2. **Index, tests first** (`api/tests/test_sessions_today.py`):
   - `test_stale_read_uses_the_analyzed_index`: insert a user, account, a few analyzed games and a session. `SET LOCAL enable_seqscan = off` (the test table is tiny, so the planner would pick a seq scan anyway). Run `EXPLAIN` on the stale read statement. Assert `ix_games_analyzed` appears in the plan.
   - To make the statement testable, split `_read` into `_read_statement(*where) -> Select` and `_read`. No behavior change.
   - `test_migrations.py` already compares models to migrations, so it covers the mirror.
3. **Migration** `api/migrations/versions/<rev>_games_analyzed_index.py`, down_revision `e3a91c5f7b20`. `op.create_index("ix_games_analyzed", "games", ["linked_account_id", "analyzed_at"], postgresql_where=sa.text("analyzed_at IS NOT NULL"))`. Downgrade drops it. Hand-written, LF, ruff format.
4. **Model** `api/src/premove/db/models.py`: add the matching `Index("ix_games_analyzed", "linked_account_id", "analyzed_at", postgresql_where=text("analyzed_at IS NOT NULL"))` to `Game.__table_args__`, with a one-line comment (serves the stale check in `sessions.today`).
5. **Dependency** (plan step 11): add `redis>=8.1.0` to `api/pyproject.toml`. `uv lock`. Confirm the lock diff adds no package (redis 8.1.0 is already there through taskiq-redis).
6. **Cache tests first** (new `api/tests/test_today_cache.py`), using an in-memory `TodayCache` fake that overrides `get_today_cache`:
   - A hit skips the session query (count statements with a `before_cursor_execute` listener).
   - A cached entry for another local day is a miss and rebuilds.
   - An upload on the stored path drops the entry. The 200 "analyzed before" path does not.
   - `PUT /training-settings` drops the entry.
   - The empty case is not stored.
   - `ValkeyTodayCache` on `DEAD_VALKEY_URL`: `get` returns None, `put` and `drop` do not raise, and a warning is logged.
7. **Cache** (new `api/src/premove/sessions/cache.py`, plan step 12):
   - `CachedToday(TodaySession)` adds `timezone: str`.
   - `TodayCache` protocol: `get(user_id) -> CachedToday | None`, `put(user_id, entry)`, `drop(user_id)`.
   - `ValkeyTodayCache` wraps `redis.asyncio.Redis`. Key `session-today:{user_id}`. JSON via `model_dump_json`. TTL 86,400 s. Each `RedisError`/`OSError` logs a warning and acts as a miss.
   - `get_today_cache(request) -> TodayCache` reads `request.app.state.today_cache`. `TodayCacheDep` Annotated alias.
8. **Lifespan** (`main.py`, step 13): build `ValkeyTodayCache(Redis.from_url(valkey_url))` next to the broker. Close it with `aclose()` in `finally`. The client connects lazily, so `TestClient` startup needs no Valkey.
9. **Route** (`sessions/router.py`, step 14): `get` the entry. When `local_day(entry.timezone, now) == entry.day`, return it with no session query. Otherwise call `today_session`. `today_session` must return the timezone it used, so it returns `(TodaySession, timezone)` or the route reads it in the same `_settings` query. Pick: add `timezone` to an internal return, keep the public `TodaySession` schema unchanged. `put` only when `status != "empty"`.
10. **Invalidation** (step 15): `upload_analysis` stored path and `put_training_settings` take `BackgroundTasks` and `TodayCacheDep`, then `background.add_task(cache.drop, user.user_id)`. Background tasks run after `get_db` commits.
11. **conftest**: the `app` fixture overrides `get_today_cache` with the in-memory fake, so existing route tests never touch Valkey.
12. **Docs** (step 16): phase-d-decisions "Session today" block gains the cache rules and the index. Note for D5: drop the key when a session starts. ARCHITECTURE `sessions` row gains `cache`. Docstrings on new public names.
13. Checks (below). `docker compose up -d postgres` for the suite. Then `docker compose stop`.
14. Push, open PR (Shrish's name only, no co-author lines), run /handoff.

## Files
- New: `sessions/cache.py`, `migrations/versions/<rev>_games_analyzed_index.py`, `tests/test_today_cache.py`.
- Change: `pyproject.toml`, `uv.lock`, `db/models.py`, `main.py`, `sessions/router.py`, `sessions/today.py` (split `_read`, return timezone), `games/router.py`, `profile/training_settings.py`, `tests/conftest.py`, `tests/test_sessions_today.py`, docs.
- No `.env.example` change: `VALKEY_URL` exists.
- Estimate: about 330 changed lines. Under the 400 split limit.

## New dependencies
- `redis` (redis-py, MIT), approved in the source plan decision 5. No new package in the lock.

## Risks
- Cache race from the source plan: a read before an upload commit can write the old body after the drop. TTL bounds it to a day. Accepted.
- The index adds a small write cost on each analysis upload. One index entry per analyzed game.

## Verification
- `uv run pytest tests -q --tb=short --basetemp <job tmp>/pt` with Docker Postgres: all pass, including the EXPLAIN test and `test_migrations`.
- `uv run alembic upgrade head` then `downgrade -1` then `upgrade head` on the test DB (covered by `test_migrations` if it round-trips; else run by hand).
- `uv run mypy`, `uv run ruff check`, `uv run ruff format --check`: clean.
- `git diff --stat main...feat/session-today-cache`: about 330 lines.
- `docker compose stop` after the suite.
