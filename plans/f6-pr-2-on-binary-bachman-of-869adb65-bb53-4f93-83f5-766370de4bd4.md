# F6 PR 2: account deletion and data export API

- Status: done (steps 1 to 12, PR #127)
- Session: F6 PR 2 of 3 (docs/product/phase-f-decisions.md, Session plan row F6)
- Task: `privacy` API module with the table map, `POST /me/delete`, `GET /me/export`, API client
- Branch: `feat/privacy-delete`, from main at c3c29ef (PR #126 merged)
- Date: 2026-12-03
- Parent plan: `plans/phase-f-session-f6-whimsical-map-of-d42130d5-302d-42fb-8ef1-1842cbf5ce57.md`, "PR 2 design" and its Cowork Review (2026-12-02)

## Context
- PR 1 (18+ gate) merged as c3c29ef. No failing tests. PR 2 builds the API half of deletion and export.
- The parent plan fixes the design, the table map (21 tables) and Decisions 2, 3 and 6. This plan does not reopen them.
- Cowork's required change: `POST /me/delete` returns 403 unless `Origin` equals `app_url`. A missing `Origin` is 403 too.
- Cowork's note: keep the game-key order in a test. Read keys before the user delete. Remove unshared `game_exports` after it. One transaction.
- Shrish adds: one line in the F9 row of phase-f-decisions.md. Backup retention must stay within the 8-week window.

## Goal
- A signed-in user can download their data as JSON and delete their account and every user row.
- A guard test fails when a new table has no deletion rule.

## Steps (in order, with file paths)
1. `git switch main; git pull; git switch -c feat/privacy-delete`.
2. Start Docker (Postgres, Valkey). Check free RAM first.
3. Write `api/tests/test_privacy.py` first (list under Tests). Run it, expect failures on import.
4. `api/src/premove/privacy/__init__.py`: module docstring only.
5. `api/src/premove/privacy/tables.py`:
   - `USER_TABLES: dict[str, Callable[[UUID], Select]]`. Each entry returns a select of that table's rows for one user id. Owner paths follow the parent plan's table map. `games` and `move_analysis` join through `linked_accounts`. `items` filters `source = 'user_game'` and joins through `origin_game_id`. `auth_tokens` joins `users.email`. `game_exports` filters keys used by the user's games.
   - `SHARED_TABLES = frozenset({"eval_cache", "lichess_puzzles", "concepts"})`.
   - `items` appears only in `USER_TABLES`. Its puzzle rows are shared, but the table has a user rule, so the guard counts it once.
   - `EXPORT_LEAVES_OUT = {"move_analysis", "game_exports"}` (Decision 2). `SECRET_COLUMNS = {"auth_sessions": {"token_hash"}, "auth_tokens": {"token_hash"}, "push_subscriptions": {"p256dh", "auth"}}`.
6. `api/src/premove/privacy/store.py`:
   - `delete_user(db, user_id) -> None`. Order, all on the request's connection, so one transaction:
     1. Read the user's email and the set of `games.game_key` for the user.
     2. `DELETE FROM users WHERE id = :id`. Cascades remove the 15 cascade tables.
     3. Delete `auth_tokens` by email when the email is set.
     4. Delete `game_exports` rows whose key is in the set and that no remaining `games` row uses.
   - Keys come first because step 2's cascade removes the `games` rows that name them.
   - `export_user(db, user_id) -> dict[str, list[dict]]`. One key per user table minus `EXPORT_LEAVES_OUT`. Drops `SECRET_COLUMNS`. UUIDs and datetimes become strings through FastAPI's `jsonable_encoder`.
7. `api/src/premove/privacy/router.py`:
   - `require_app_origin(request, settings)` dependency. Raises 403 "Request origin not allowed." unless `request.headers.get("origin") == settings.app_url.rstrip("/")`. A missing header also gets 403.
   - Why it works through the web proxy: browsers send `Origin` on every form POST. The Next rewrite of `/api` forwards it unchanged.
   - `POST /me/delete` (dependency above): `delete_user`, `today_cache.drop(user_id)`, `clear_session_cookie`, 303 to `{app_url}/?deleted=1`. Same shape as `auth/router.py` `sign_out`.
   - The cache drop runs after the delete. A Valkey error only logs (`TodayCache.drop`), so it cannot undo the delete.
   - `GET /me/export`: `JSONResponse` of `export_user`, with `Content-Disposition: attachment; filename=premove-export-<YYYY-MM-DD>.json` (UTC date).
   - Route docstrings name the 403 and 401 cases. They feed openapi.json.
8. `api/src/premove/main.py`: import `privacy_router`, add it to `MODULE_ROUTERS`. It inherits `require_user` and the rate limit.
9. Run `pytest -q --tb=short -p no:cacheprovider tests/test_privacy.py tests/test_auth.py` until green. Then `ruff check`, `ruff format --check`, `mypy src tests`.
10. Regenerate the API client (docs/how-to/regenerate-the-api-client.md): `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`, `npm run typecheck -w @premove/web`.
11. Docs (see Docs). Then stop Docker.
12. Commit on `feat/privacy-delete` (named paths only), push, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `api/src/premove/privacy/__init__.py`, `tables.py`, `store.py`, `router.py` (~230 source lines)
- Create: `api/tests/test_privacy.py` (~300 lines)
- Change: `api/src/premove/main.py` (2 lines)
- Change: `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts` (generated)
- Create: `docs/reference/data-deletion.md`
- Change: `ARCHITECTURE.md`, `docs/reference/glossary.md`, `docs/product/phase-f-decisions.md` (F9 row), parent plan status line

The parent plan placed `delete_user` in `tables.py`. This plan moves it and `export_user` to `store.py`. The map stays data, the queries stay in the module's usual store file (focus, sessions use `store.py`).

## Tests (written first)
`api/tests/test_privacy.py`. DB tests use the `api` fixture (httpx ASGITransport on the rollback connection) and `conftest.sign_in`. One seed helper gives a user one row in every user table.
- `test_every_table_is_classified`: `USER_TABLES` and `SHARED_TABLES` are disjoint. Their union equals `Base.metadata.tables`.
- `test_delete_removes_every_user_table`: seed users A and B. Delete A. Every owner filter counts 0 for A. B's counts are unchanged.
- `test_delete_reads_game_keys_before_user_delete`: A owns key k1 alone and shares k2 with B. After delete, k1 is gone and k2 stays. If the keys were read after the user delete, the cascade would hide k1 and it would stay. This test pins the order.
- `test_delete_runs_in_one_transaction`: run `delete_user` inside `db.begin_nested()` and roll the savepoint back. The user, its games and k1 all exist again. Both steps used the same transaction.
- `test_delete_removes_auth_tokens_by_email`: A's token goes, another email's token stays.
- `test_delete_drops_today_cache`: the `today_cache` fixture has no entry for A afterwards.
- `test_delete_clears_cookie_and_redirects`: 303, `Location` is `{app_url}/?deleted=1`, the session cookie is cleared, and `GET /me` then returns 401.
- `test_delete_signed_out_is_401`.
- `test_delete_wrong_origin_is_403`: `Origin: https://evil.example`. 403, and the user row still exists.
- `test_delete_missing_origin_is_403`: no `Origin` header. 403, and the user row still exists.
- `test_export_has_every_user_table`: keys equal `USER_TABLES` minus `EXPORT_LEAVES_OUT`. `games` rows carry the Lichess game id.
- `test_export_holds_no_secrets`: no `SECRET_COLUMNS` name appears in any row.
- `test_export_holds_only_own_rows`: B's rows are absent from A's export.
- `test_export_sets_attachment_header`, `test_export_signed_out_is_401`.

## Done means (each check has a command and its expected result)
- `cd api; uv run pytest -q --tb=short -p no:cacheprovider tests/test_privacy.py tests/test_auth.py tests/test_migrations.py` passes.
- `uv run ruff check; uv run ruff format --check; uv run mypy src tests` report no errors.
- `git diff --exit-code -- packages/api-client` exits 0 after step 10 reruns.
- `npm run typecheck -w @premove/web` passes.
- CI on the PR: all jobs green.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `docs/reference/data-deletion.md`: the parent plan's table map, the Valkey keys, Lichess and backups. States that a job running during deletion fails on the missing foreign key and writes nothing back. States the Origin check.
- `ARCHITECTURE.md`: the `privacy` module line.
- `docs/reference/glossary.md`: "user table" and "shared table".
- `docs/product/phase-f-decisions.md`, F9 row: add "Backup retention stays within the 8-week window the privacy page states."
- Parent plan status line: PR 2 in progress.
- Module and route docstrings for every public function.

## Decisions for Shrish (plain language: options, recommendation, why)
- None new. Decisions 1 to 6 hold from the parent plan. The Origin check follows Cowork's required change.

## Risks and things out of scope
- A future web change that posts the delete form from another origin gets 403. That is the intent.
- `app_url` ends without a slash today. The check strips a trailing slash so a config typo does not lock users out.
- Size: ~230 source lines, ~300 test lines, plus generated client and docs. Under the 400 source-line split rule.
- Out of scope: the web `/privacy` and `/account` pages and the deleted notice (PR 3). Backup purge (F9). Sentry and PostHog (F9, F10).

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. `api/src/premove/privacy/` is a module inside the existing package.

## Review (Cowork, 2026-12-03)

Verdict: approved. No required changes. Build it.

### Checked
- The Origin check matches the required change: wrong and missing Origin both give 403, and both tests assert the user row survives.
- The key-order test pins the step that would silently leak `game_exports` rows. The savepoint test proves one transaction. Both are better than the parent plan asked for.
- Moving `delete_user` and `export_user` to `store.py` follows the module pattern. Accepted.

### Notes, not blocking
- Local dev: the browser's Origin is exactly what the address bar shows. Opening `localhost:3000` while `APP_URL` is `http://127.0.0.1:3000` gets 403. Say so in data-deletion.md so a local 403 is not read as a bug.
- Before writing the `game_exports` rule, grep the models for every column that holds a game key, not only `games.game_key`. If any other table reads `game_exports`, its rows must count as "still used".
- `GET /me/export` is a GET with the session cookie. A cross-site page can trigger the download but cannot read it, because no CORS header is set. Keep it that way: no CORS on `/me/*`.
