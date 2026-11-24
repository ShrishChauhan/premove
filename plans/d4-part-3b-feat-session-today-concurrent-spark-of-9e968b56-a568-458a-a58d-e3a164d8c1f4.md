# D4 part 3b: GET /sessions/today

- Status: in progress. 3b-1 (steps 1 to 10, with Cowork change 1 replacing step 7) done in PR #81. 3b-2 starts at step 11
- Session: D4 part 3b (split in two: 3b-1 this session, 3b-2 next)
- Task: `GET /sessions/today` with build on open, `SessionExists` handling, stale on upload, the empty case and the Valkey cache. Plus the two store fixes from the 3a-2 review.
- Branch: 3b-1 `feat/session-today`. 3b-2 `feat/session-today-cache`.
- Date: 2026-11-24

## Context
coach-and-scale-design.md section 5.2 replaces the 03:00 batch with build on open. Part 3a-2 shipped `load_inputs`, `compose` and `save_session`. This part puts them behind one route. The 3a-2 review asked for two store fixes. The pool query sends used puzzle ids as a literal `NOT IN` list. `_used` unnests every session the user ever had. Both grow with account age.

The estimate is about 750 changed lines, over the 600 limit. The plan splits at the cache:
- **3b-1** (about 520 lines): store fixes, the route, the empty case, `SessionExists`, stale on upload. No new dependency.
- **3b-2** (about 250 lines): the Valkey cache and its invalidation. It adds the one dependency.

## Goal
- A signed-in user calls `GET /sessions/today` and gets today's session. Today is the user's local date from `users.timezone`.
- The first call builds and saves the session. Later calls read the saved row. A parallel second build returns the first build's row.
- A new analysis upload removes today's unstarted session. The next call builds a new one. A started session never changes.
- With no moves and no puzzles, the route returns an empty session and saves nothing.
- 3b-2: the response sits in Valkey for a day. The database row stays the source of truth.

## Steps (in order, with file paths)

### Part 3b-1 (`feat/session-today`, this session)
1. Create `feat/session-today` from main. Confirm #80 is merged first.
2. **Store fix, bounded `_used`** (`api/src/premove/sessions/store.py`). Add `USED_PUZZLE_DAYS = 180`. Add `_recent_entries(user_id, since)`: the user's sessions with `scheduled_for >= since`, unnested to `(scheduled_for, item_id)`. The `(user_id, scheduled_for)` unique index serves the range. `_used` reads only `day - USED_PUZZLE_DAYS` onward. Moves keep the 14-day rule inside that set. Cost now grows with the window, not account age.
3. **Store fix, `NOT EXISTS`** (`store.py`). `_pool` takes `user_id` and `since` instead of the id set. `fresh` becomes `NOT EXISTS (SELECT 1 FROM recent entries JOIN items ON items.id = entry.item_id WHERE items.puzzle_id = lichess_puzzles.puzzle_id)`. Build `recent` once as a CTE so all 12 pool parts share it. The SQL text and bound parameter count no longer depend on the used puzzles. `load_inputs` stays at six queries. `used_puzzle_ids` still fills `PlannerInput` from `_used`.
4. **Response schema** (new `api/src/premove/sessions/schemas.py`). `TodayItem`: `item_id`, `role`, `kind`, `source`, `epd`, `solution_uci`, `themes`, `rating` (None for own-game items). `TodaySession`: `day`, `session_id` (None when empty), `status` (`scheduled`, `started`, `completed`, `missed` or `empty`), `items`. The close item shows its stored kind. Its role `close` marks it as a review.
5. **Service** (new `api/src/premove/sessions/today.py`). Pure helpers first, tests first:
   - `local_day(timezone, now) -> date`: `now.astimezone(ZoneInfo(timezone)).date()`.
   - `session_seed(user_id, day) -> int`: the first 8 bytes of SHA-256 over `"{user_id}/{day.isoformat()}"`. Python `hash()` changes per process, so it is not used.
   - `class SetupMissing(Exception)`.
   - `today_session(conn, user_id, now) -> TodaySession`:
     1. One query: `users.timezone` outer-joined to `training_settings.session_minutes`. No settings row raises `SetupMissing`.
     2. `day = local_day(...)`. Read the `(user_id, day)` session row. Found: go to step 5.
     3. `load_inputs`, then `compose(inputs, minutes, session_seed(user_id, day))`. An empty plan returns `TodaySession(status="empty", session_id=None, items=[])`. Nothing is saved.
     4. `save_session` inside `conn.begin_nested()`. On `SessionExists` the savepoint rolls back the item rows this build added. Read the row again. In READ COMMITTED the new statement sees the other build's committed row.
     5. One query reads the items by `item_ids`. Build the items in `item_ids` order with `item_roles`.
   - `mark_today_stale(conn, user_id, now) -> None`: read `users.timezone`, then delete the user's session for the local day when `status = 'scheduled'` and it has no attempts. "Started" means a status other than `scheduled` or any attempt. Item rows stay: they are shared.
6. **Route** (new `api/src/premove/sessions/router.py`). `GET /sessions/today`, response model `TodaySession`. `CurrentUser` and `Db` as in `profile/training_settings.py`. A `utc_now()` dependency returns `datetime.now(UTC)`. Tests override it, so the local day is fixed. `SetupMissing` maps to 409 "Setup not done". Register the router in `MODULE_ROUTERS` in `api/src/premove/main.py`, so `require_user` covers it.
7. **Stale on upload** (`api/src/premove/games/router.py`). In `upload_analysis`, after the `analyzed_at` update on the stored path, call `mark_today_stale(db, user.user_id, datetime.now(UTC))`. The 200 "analyzed before" path stores nothing, so it marks nothing.
8. Export `today_session`, `mark_today_stale`, `local_day`, `session_seed` and `SetupMissing` in `sessions/__init__.py`. Regenerate the OpenAPI file with the existing `openapi_export` command, if the repo commits it.
9. Docs (see Docs). Run the checks in "Done means". Smoke on the dev DB with Docker Postgres: open twice, upload, open again. Stop Docker.
10. Push `feat/session-today`, open the PR, confirm CI is green, run /handoff.

### Part 3b-2 (`feat/session-today-cache`, next session, after 3b-1 merges)
11. Declare `redis>=8.1.0` in `api/pyproject.toml`. Run `uv lock`. The lock already holds redis 8.1.0 through taskiq-redis.
12. New `api/src/premove/sessions/cache.py`. A `TodayCache` protocol with `get(user_id)`, `put(user_id, entry)` and `drop(user_id)`. `ValkeyTodayCache` wraps `redis.asyncio.Redis`. Key `session-today:{user_id}`. Value: JSON of `TodaySession` plus `timezone`. TTL 86,400 s. Every Valkey error logs a warning and acts as a miss, so a Valkey outage never fails the route.
13. `main.py` lifespan builds the client from `valkey_url` and closes it on shutdown. A `get_today_cache` dependency reads it from `app.state`.
14. Route: on a hit, compare `local_day(entry.timezone, now)` with `entry.day`. Equal returns the cached body with no session query. Otherwise build as in 3b-1, then `put`. The empty case is not cached, so a puzzle load or upload shows up on the next open.
15. Invalidate with `drop(user_id)`: in `upload_analysis` on the stored path, and in `PUT /training-settings` (timezone or length change). Run `drop` as a FastAPI background task. `get_db` commits before the response, so the drop runs after the commit. D5 must also `drop` when a session starts. The docs note this.
16. Docs, checks, push, PR, CI, /handoff.

## Files to create or change
- 3b-1 new: `api/src/premove/sessions/schemas.py`, `api/src/premove/sessions/today.py`, `api/src/premove/sessions/router.py`, `api/tests/test_sessions_today.py`.
- 3b-1 change: `api/src/premove/sessions/store.py`, `api/src/premove/sessions/__init__.py`, `api/src/premove/main.py`, `api/src/premove/games/router.py`, `api/tests/test_session_store.py`, `api/tests/test_games.py`, docs below.
- 3b-2 new: `api/src/premove/sessions/cache.py`, `api/tests/test_today_cache.py`.
- 3b-2 change: `api/pyproject.toml`, `uv.lock`, `main.py`, `sessions/router.py`, `games/router.py`, `profile/training_settings.py`, `.env.example` only if a new variable appears (none planned).

## Tests (written first for chess logic)
Run with `uv run pytest api/tests -q --tb=short --basetemp <job tmp>` and Docker Postgres.

`test_session_store.py` (3b-1, first):
- `test_used_puzzles_come_from_the_last_180_days`: replaces `test_used_puzzles_are_from_every_session_of_the_user`. A puzzle used 181 days ago is fresh again. One used 100 days ago stays out.
- `test_pool_leaves_out_used_puzzles` stays and passes with `NOT EXISTS`.
- `test_pool_ignores_another_users_used_puzzles`.
- `test_pool_query_does_not_grow_with_used_puzzles`: the captured pool SQL and its parameter count are equal for 0 and 40 used puzzles.
- `test_load_inputs_runs_six_queries` stays green.

`test_sessions_today.py` (3b-1). Helpers come from `test_session_store.py` and `conftest.sign_in`:
- `test_local_day_uses_the_timezone`: 20:00 UTC on Nov 24 is Nov 25 in Asia/Kolkata and Nov 24 in America/New_York.
- `test_seed_is_stable_and_differs_by_day_and_user`.
- `test_today_needs_sign_in`: 401.
- `test_today_needs_setup`: 409 "Setup not done".
- `test_first_open_builds_and_saves_the_session`: one row for the local day. Items come in play order with roles warm_up first, close last.
- `test_second_open_returns_the_same_session`: same id, one row.
- `test_session_length_follows_training_settings`: 5 minutes gives fewer core items than 10.
- `test_the_local_day_decides_the_row`: Kolkata user at 20:00 UTC gets `scheduled_for` of the next day.
- `test_empty_inputs_give_an_empty_session`: no games, no puzzles. 200, `status` empty, `session_id` null, `items` empty, no row.
- `test_a_saved_row_wins_over_a_new_build`: a row inserted for the day before the call comes back unchanged, even when inputs changed.
- `test_parallel_builds_return_one_session`: two real connections on the test DB, committed setup data. Connection A builds and does not commit. B starts its build in a task and blocks on the shared rows. A commits. B returns A's session id. One row. The test deletes its user, items and puzzles in `finally`.
- `test_stale_session_is_rebuilt`: `mark_today_stale`, then open, gives a new session id.
- `test_mark_today_stale_keeps_a_started_session`, `..._keeps_a_session_with_attempts`, `..._keeps_other_days`.

`test_games.py` (3b-1):
- `test_upload_removes_todays_unstarted_session`: `own_game`, a session row for today, upload with no moves, the row is gone.
- `test_repeat_upload_keeps_the_session`: the 200 path deletes nothing.

`test_today_cache.py` (3b-2). An in-memory `TodayCache` fake overrides the dependency. CI's API job has no Valkey, and fakeredis would be a new dependency.
- A hit skips the session query (count statements). A day change is a miss. An upload drops the entry. A settings change drops it. The empty case is not stored. A Valkey client on the dead test URL still serves the session.

## Done means (each check has a command and its expected result)
- `uv run pytest api/tests -q --tb=short` with Docker Postgres: all pass, no skips added.
- `uv run mypy`: no errors.
- `uv run ruff check` and `uv run ruff format --check`: clean.
- `git diff --stat main...feat/session-today`: about 520 lines or fewer.
- Smoke on dev DB: two opens return one id. An upload then an open returns a new id. Docker stopped after.
- CI green on the PR.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `docs/product/phase-d-decisions.md`: a "Session today (D4 part 3b)" block. Build on open, seed rule, empty case, stale rule, 180-day used-puzzle window, `NOT EXISTS`. Update the "Pool" bullet. 3b-2 adds the cache rules.
- `docs/product/coach-and-scale-design.md` 5.2: one line that 3b uses delete for "stale". Change only if Shrish picks that option.
- `ARCHITECTURE.md`: `sessions` row gains `today` and `router`.
- `docs/reference/glossary.md`: "stale session" if missing.
- Docstrings on every new public function.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **How "stale" works.** (a) Delete today's unstarted row. The next open finds no row and builds. (b) Add a `stale` status or column with a migration. Recommend (a): no migration, one code path, and the row never held attempts. Cost: the record of what the user saw before the upload goes.
2. **Used-puzzle window.** The 3a-2 rule kept puzzles out forever. Bounding it means old puzzles can return. Options: 90, 180 or 365 days. Recommend 180. At about 6 puzzles a day that is at most about 1,100 rows per scan, from an index range.
3. **No training settings yet.** (a) 409 "Setup not done". (b) Build a 10-minute session anyway. Recommend (a): the web app sends users to setup first, and 409 does not look like a missing route.
4. **Empty case.** Return 200 with `status: "empty"` and no items. Save nothing and cache nothing. Recommend this. The schema needs at least one item per row, and the next open after an import retries.
5. **Valkey client (3b-2).** (a) Declare `redis` directly. It is already in the lock through taskiq-redis. (b) Add the `valkey` package. Recommend (a): no new download, same MIT license, and Valkey speaks the Redis protocol.

## Risks and things out of scope
- Cache race (3b-2): a request that read the old row before an upload commits can write it back after the drop. The window is a few milliseconds. The TTL bounds it to a day. A fence (version counter) is out of scope.
- A started session can show a `scheduled` status from cache until D5 drops the key on start. D5 owns that.
- A length change keeps today's saved row. It applies from the next day.
- `_solved` still reads every correct attempt. It grows with account age. Not in this task's review list. Logged for a later part.
- Prewarm (D6), focus invalidation (focus check-in) and the browser import (D3 follow-up) are out of scope.
- The parallel-build test commits rows to the test DB. Its `finally` cleanup must run, or later pool tests see extra puzzles. Unique puzzle ids with a `par` prefix make leftovers easy to find.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- 3b-1: None.
- 3b-2: `redis` (redis-py, MIT) as a direct API dependency. Reason: the cache needs a Valkey client. taskiq-redis already installs redis 8.1.0, so the lock gains no new package. Declaring it directly stops the API from leaning on a transitive import. Taskiq's broker has no key-value API for the cache.

## Review (Cowork, 2026-11-24)

Verdict: approved with changes. The split, the store fixes, the seed, the savepoint and the parallel-build test are right. One design change: decide staleness when the user opens the app, not when an upload arrives.

### Required changes
1. Stale is a read-time check, not a delete on upload. Reason: the browser uploads up to 20 games per open, one request each, while the user may already see today's session. A delete on upload removes the row under an open screen. D5 attempts on that id then fail. It also adds up to 20 writes per open.
   - Drop step 7 and `mark_today_stale`. `upload_analysis` does not touch sessions in 3b-1. In 3b-2 it only drops the cache key.
   - In `today_session`, when a saved row is found: it is stale when its status is `scheduled`, it has no attempts, and one of the user's games has `analyzed_at > sessions.created_at`. One `EXISTS` query. A started or attempted row is returned as is.
   - Stale: in one savepoint, delete the old row (`status = 'scheduled'` and no attempts, in the WHERE clause), then build and save as in step 5.3 and 5.4. The attempts FK cascades on delete, so the guard must sit in the DELETE itself.
   - Two parallel opens on a stale row: the second DELETE finds nothing, its save raises `SessionExists`, and it reads the first one's row. Add this case to the parallel-build test or a second test.
   - Tests: replace the `mark_today_stale` tests with: an upload after the build gives a new session on the next open; a row with an attempt stays; a `started` row stays; an upload with no new analysis keeps the row. Drop the two `test_games.py` cases, or keep one that proves the upload leaves the session row alone.
2. Docs. phase-d-decisions records the read-time rule. coach-and-scale-design 5.2 point 3 gets one line: staleness is checked on open against `games.analyzed_at`, so no write happens on upload.
3. Note for D5 in phase-d-decisions: the first open of the day builds before that open's uploads finish. D5 decides whether the client calls `/sessions/today` after the import, or shows the built session and rebuilds on the next open.

### Decisions
1. Superseded by required change 1. No migration. The row keeps `created_at` as the build time.
2. Accepted: 180 days.
3. Accepted: 409 "Setup not done".
4. Accepted: 200 with `status: "empty"`, nothing saved or cached.
5. Accepted: declare `redis` directly in 3b-2.
