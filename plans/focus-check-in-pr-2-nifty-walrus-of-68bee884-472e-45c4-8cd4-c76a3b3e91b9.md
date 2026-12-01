# Focus check-in PR 2: routes and client

- Status: done (PR #121, CI green). Cowork review folded in, Decisions 1 and 2 approved as recommended.
- Session: Focus check-in PR 2 (parent plan `plans/the-focus-check-in-row-delegated-whistle-of-edfa812b-53cd-4978-8ba9-0628f5efec55.md`, its Cowork review applies)
- Task: `GET /focus`, `GET /focus/check-in`, `PUT /focus`, the API client, plus four review fixes
- Branch: `feat/focus-check-in-api` from main (PR #120 merged as 828b39d)
- Date: 2026-12-01

## Handoff summary
- PR 1 (#120) merged: `user_focus` table, proposal, templates, `check_in`, store and today changes.
- No failing tests. 692 API tests passed on PR 1.
- `source_for` (proposed, alternative, chosen) was left for this PR.
- Next step: this PR, then PR 3 `feat/focus-check-in-web` from main after this merges.

## Goal
- The home page reads the active focus and `due` in one query. No moves load.
- The `/focus` page reads both check-in turns in one call.
- A save writes one row, drops the today cache, and returns the confirm text. A double tap writes nothing new.

## Design

### `GET /focus` in one query
- One statement: `users` outer join `training_settings`, left join lateral the active `user_focus` row.
- The local day is computed in SQL: `CAST(timezone(users.timezone, :now) AS date)`. Postgres `timezone(zone, timestamptz)` returns the local wall time. `now` comes from the existing `utc_now` dependency, so tests can fix the day.
- The lateral subquery repeats the `active_focus` rule: `starts_on <= day <= ends_on`, newest by `agreed_at`, then `id`, limit 1. `ix_user_focus_user_agreed` serves it.
- No settings row gives 409 "Setup not done", as `/sessions/today` does.
- Response `FocusStatus`: `due` (no active row), `active` (`kind`, `label`, `ends_on`) or null.

### Fix 1: the game count comes from the move query
- Today `recent_moves` returns moves only. Counting games in a second query could read a different set.
- Change: the `recent` subquery adds `least(count(*) over (), RECENT_GAMES)` as `games`. Postgres computes window functions before `LIMIT`, so `least` caps it at 20.
- `recent_moves` returns `RecentMoves(games: int, moves: tuple[MoveRow, ...])`, a frozen dataclass in `store.py`. `load_inputs` reads `.moves`. Same query count.
- Edge case: games analyzed but no owner move rows give zero rows, so `games` is 0. The ask turn then says "Analyze a few games first." Accepted and documented in the docstring.

### Fix 2: a double tap saves once
- `PUT /focus` first reads the settings with `SELECT ... FOR UPDATE OF users`. This locks the user row, so two parallel saves run one after the other.
- It then reads the active row for today (focus, starts_on, ends_on). When the active focus equals the requested kind, it inserts nothing, whatever its `starts_on`. It answers 200 with that row's confirm text and does not drop the cache. A repeat tap on a later day must not restart the 7 days or split the D7 history (Cowork review, change 1).
- A new save answers 201. This mirrors `POST /sessions/{id}/attempts` (201 new, 200 repeat). See Decision 1.
- A different focus on the same day still saves. So does the same focus again after a change (A, B, A), since the active kind differs each time. A unique index would block that, so the lock does the job instead.

### `source_for`
- Pure, in `focus/proposal.py`: `source_for(kind, entries) -> tuple[Source, int]`.
- `proposed` when `kind` is the top ranked kind. `alternative` when it is another ranked kind. `chosen` when it is not ranked.
- `misses` is the kind's count from `evidence`, ranked or not.

### Small fixes
- Fix 3: rewrap the `api/src/premove/sessions/today.py` module docstring, lines 3 to 5, so every line is under 100 characters.
- Fix 4: `proposal._key` raises `ValueError("An own-game item needs game_id and ply.")` instead of `assert`. `python -O` strips asserts. A raise keeps the check.

## Steps (in order, with file paths)
1. Branch `feat/focus-check-in-api` from main.
2. Tests first, pure: `api/tests/test_focus_proposal.py` adds `source_for` cases (proposed, alternative, chosen with its count, no moves gives chosen with 0) and `_key` raising on an item without an origin.
3. `api/src/premove/focus/proposal.py`: `source_for`, `Source` literal, the `_key` raise.
4. Tests first, store: `api/tests/test_session_store.py` adds `recent_moves` cases. `games` equals the analyzed games when fewer than 20, and 20 with 21. Unanalyzed games do not count.
5. `api/src/premove/sessions/store.py`: `RecentMoves`, the `games` column, `load_inputs` reads `.moves`. Update other callers of `recent_moves` found by grep.
6. `api/src/premove/sessions/today.py`: docstring rewrap.
7. Tests first, routes: `api/tests/test_focus_routes.py` (list under Tests).
8. `api/src/premove/focus/schemas.py`: `FocusActive`, `FocusStatus`, `FocusProposal`, `FocusChoice`, `CheckInAnswer`, `FocusBody`, `FocusSaved`. All names are new across modules.
   - `CheckInAnswer`: `due`, `active`, `state`, `games`, `proposals`, `choices`, `propose_text`, `ask_text`.
   - `FocusBody`: `focus: Focus`. Pydantic gives 422 on an unknown kind.
   - `FocusSaved`: `kind`, `label`, `source`, `starts_on`, `ends_on`, `confirm`.
9. `api/src/premove/focus/store.py`: `focus_status(conn, user_id, now)` (the one query), `lock_settings(conn, user_id)` (timezone with the row lock), `insert_focus(...)`. Raises `SetupMissing` from `sessions.today`.
10. `api/src/premove/focus/router.py`, prefix `/focus`, tag `focus`. Reuse `CurrentUser`, `Db`, `Now` and `TodayCacheDep`.
    - `GET /focus` returns `FocusStatus`.
    - `GET /focus/check-in`: settings, `active_focus`, `recent_moves`, then `check_in(moves, games)`. Returns `CheckInAnswer`.
    - `PUT /focus`: lock, double-save check, `recent_moves`, `source_for`, insert, `background.add_task(cache.drop, user_id)`. Returns `FocusSaved`, 201 new or 200 repeat.
11. Register `focus_router` in `api/src/premove/main.py` in the `protected` list, before `include_router` runs.
12. Regenerate the client: `uv run python -m premove.openapi_export packages/api-client/openapi.json`, then `npm run generate -w @premove/api-client`.
13. Docs step (below).
14. Push `feat/focus-check-in-api`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `api/src/premove/focus/{schemas,store,router}.py`, `api/tests/test_focus_routes.py`.
- Change: `api/src/premove/focus/proposal.py`, `api/src/premove/profile/training_settings.py` (only if the timezone guard finds missing zones), `api/src/premove/sessions/store.py`, `api/src/premove/sessions/today.py`, `api/src/premove/main.py`, `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts`, `api/tests/test_focus_proposal.py`, `api/tests/test_session_store.py`.
- Estimate: about 250 source lines without tests and generated files.

## Tests
- All three routes: 401 signed out, 409 without settings.
- `GET /focus`: `due` true with no row. Label and `ends_on` with an active row. An expired row and another user's row give `due` true. The local day follows the timezone near midnight. One query, counted with the `before_cursor_execute` listener used in `test_session_store.py`.
- `GET /focus/check-in`: `propose` with evidence when a kind has 2 misses. `ask` with "Analyze a few games first." with no games. `games` matches the analyzed games. `active` and `due` match `GET /focus`.
- `PUT /focus`: source `proposed`, `alternative` and `chosen`, with `misses`. `starts_on` is the local day, `ends_on` 6 days later. 422 on an unknown focus. The cache drops after a new save.
- Double tap: two equal PUTs give 201 then 200 and one row. A different focus the same day adds a row. A, B, A on one day adds three rows. The docstring states the test runs sequential PUTs on the shared rollback connection, so it proves the repeat rule, not the lock.
- Repeat on a later day: A on day 1, A on day 3 gives 200, one row, `ends_on` unchanged (Cowork review, change 1).
- Timezone guard (DB): every name in `known_timezones()`, after `zone_links()` mapping, exists in `pg_timezone_names` (Cowork review, change 2). Missing names go in the issues log and get a mapping in `check_timezone` (`api/src/premove/profile/training_settings.py`, changed only if the test finds any).
- Row done: `GET /sessions/today` after `PUT /focus` returns core items of the agreed kind first.

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests` passes.
- `uv run mypy api/src api/tests` clean. `uv run ruff check` and `uv run ruff format --check` clean.
- `git diff --exit-code -- packages/api-client` exits 0 after regeneration.
- CI green on the PR.

## Docs
- `docs/product/phase-d-decisions.md`: the three routes, the double-save rule, and the PR 2 done line.
- `docs/product/design-notes.md`: one dated line for the four review fixes.
- `ARCHITECTURE.md`: the `api/src/premove/focus/` row names the router.
- Docstrings on every route. They feed `openapi.json`.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Double tap answer: 200 with the saved row and no new row (recommended), or 409. The first tap already saved the focus, so the second tap should show the same confirm line. A 409 would make the web show an error for a save that worked. Attempts already work this way.
2. Lock or unique index for the double tap: row lock on `users` (recommended). A unique index on `(user_id, starts_on, focus)` would block A, then B, then A again on one day. The lock costs nothing extra because the save reads that row anyway.

## Risks and things out of scope
- Out of scope: the web page and home link (PR 3), the Monday push and recap (D7), free text goals.
- The SQL local day must match Python `local_day`. A route test near midnight in a non-UTC zone checks both agree.
- `GET /focus/check-in` loads 20 games of moves. Only the `/focus` page calls it, per the Cowork review.

## New dependencies, services or top-level folders
- None

## Review (Cowork, 2026-12-01)

Verdict: approved with two required changes. Build after they are in the plan.

### Decisions for Shrish
- Decision 1: 200 with the saved row. Agreed. A repeat save that worked must not show an error.
- Decision 2: row lock on `users`. Agreed. A unique index would block A, B, A on one day.

### Required changes
1. Widen the repeat rule. Today a repeat needs the same focus and `starts_on` equal to today. A user who agreed to A on Monday and taps A again on Wednesday gets a new row. That silently restarts the 7 days and splits the D7 history. Change: when the active focus equals the requested kind, insert nothing and answer 200 with the active row, whatever its `starts_on`. A, B, A on one day still adds rows, since the active kind differs each time. Add a test: A on day 1, A on day 3 gives 200, one row, `ends_on` unchanged.
2. Guard the SQL local day. `GET /focus` runs `timezone(users.timezone, :now)` in Postgres. Postgres reads its own tz database, and Python reads the `tzdata` package. A zone Python knows and Postgres lacks raises a 500 on the home page. Add a DB test: every name in `known_timezones()` after `zone_links()` mapping exists in `pg_timezone_names`. Name any missing ones in the issues log and map them in `check_timezone`.

### Notes, not blocking
- The double tap test runs two sequential PUTs on the shared rollback connection. It proves the repeat rule, not the lock. State that in the test docstring. Do not add a parallel test.
- `count(*) over ()` with `least(..., RECENT_GAMES)` is correct. Window functions run before `LIMIT`. Keep the comment in the code so the reason survives.
- PUT answering 201 is valid HTTP. Keep it, matching attempts.
- Run the cache drop only after the commit. Confirm `Db` commits before background tasks run, as in the attempts route.
