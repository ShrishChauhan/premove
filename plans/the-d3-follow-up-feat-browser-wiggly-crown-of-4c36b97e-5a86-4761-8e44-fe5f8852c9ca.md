# D3 follow-up: browser import, shared Lichess limiter, guest attempts as rows

- Status: in progress. PR 1 merged (#101). PR 2 built on `feat/browser-import-web` with review change 1 (`/session` import on open, end-screen analysis). PRs 3 and 4 not started.
- Session: D3 follow-up
- Task: browser import on open, raw-lines upload endpoint, one shared Lichess limiter, server import fallback from the prewarm step, removal of the nightly all-accounts sync, guest attempts converted to `items` and `attempts` rows.
- Branch: four sequential PRs, each from main after the previous one merges. `feat/browser-import-api`, `feat/browser-import-web`, `feat/browser-import-fallback`, `feat/browser-import-guest`.
- Date: 2026-12-01

## Handoff summary
- Last session: skill tree proposal docs (PR #100). It waits for Cowork review and Shrish's merge.
- No failing tests. One open issues-log line ("lesson" term) belongs to PR #100, not this task.
- `Claude outputs/` stays untracked.
- Next step for this task: Cowork reviews this plan. No build until the plan has a Review section.

## Context
coach-and-scale-design.md 5.3 found the real scale wall. Lichess asks for one request at a time per client. The nightly job syncs every account from one server IP, so it caps near 30,000 to 80,000 accounts a day. Decision 2 (Nov 24) moves import to the browser: each user fetches their own games from their own IP and uploads the raw lines. The server imports only for reminded users whose last import is older than a day, through one limiter shared by every worker. The nightly cron goes. It must land before any public traffic.

The D3 code stays: `GameStore`, `export_lines`, `game_row`, the bulk insert. Only the trigger changes.

The D5 guest upload stores attempts as JSONB in `guest_uploads`. Each attempt carries `kind`, `role`, `game_id` and `ply`, so this task can turn it into `items` and `attempts` rows once the user's games exist.

## Goal
- A signed-in open on the home page imports new Lichess games from the browser, then analyzes them as today.
- The server never syncs all accounts. It imports only in the prewarm step, under one Valkey limiter.
- A guest upload's attempts become rows once, after the games they came from are stored.

## Steps (in order, with file paths)

### PR 1 `feat/browser-import-api`: raw-lines upload endpoint (about 280 lines without tests)
1. Tests first (see Tests). Then the code.
2. `api/src/premove/importer/sync.py`: extract `import_lines(conn, account, lines, *, now, chunk_size)` from `sync_account`. It takes any async iterator of lines, maps with `game_row`, bulk inserts, and sets `last_synced_at = now`. `sync_account` becomes a thin call: export, then `import_lines`. Also add `since_for(account)` returning `last_synced_at - SINCE_OVERLAP` or None, and `max_for(account)` returning 100 on first import, else 200. Both paths then share one rule.
3. `api/src/premove/importer/store.py`: `game_key(provider, game_id, account_id)` returns `lichess/{account_id}/{game_id}`. Update the docstring. Existing rows keep their stored `game_key`, so no migration. Reason: see Decision 1 (a forged browser line could poison another user's copy of a shared game).
4. `api/src/premove/games/imports.py` (new, keeps `games/router.py` under 300 lines): router on prefix `/games` with route class `ImportRoute(LimitedBodyRoute)`, `max_body_bytes = 8 MiB`.
   - `GET /games/import` returns `ImportPlan {username, since_ms: int | None, max: int}` for the user's Lichess account. 404 when none.
   - `POST /games/import` takes `ImportUpload {lines: list[str]}`, at most 200 lines, each at most 64 KiB. Runs `import_lines` in the request transaction with `now = utc_now()`. Returns 201 `ImportResult {new_games, skipped}`. 404 with no Lichess account.
   - The import leaves the today cache alone. New games change no session until analyzed, and the analysis upload already drops the cache.
5. `api/src/premove/games/schemas.py`: `ImportPlan`, `ImportUpload`, `ImportResult` with docstrings (they feed openapi.json).
6. `api/src/premove/main.py`: include the new router (fill sub-routers first, per lessons).
7. Regenerate `openapi.json` and `packages/api-client` types (docs/how-to/regenerate-the-api-client.md).
8. Push, open the PR, confirm CI green, run /handoff.

### PR 2 `feat/browser-import-web`: import on open (about 260 lines without tests)
1. Tests first.
2. `web/lib/lichess/games.ts`: extract `exportUrl(username, {max, since})`. Add `fetchLines(username, {max, since, signal})` returning `{ok: true, lines: string[]}` or the same failure kinds as `fetchGames`. `fetchGames` uses `exportUrl`, behaviour unchanged.
3. `web/lib/import/api.ts` (new): `fetchImportPlan` and `uploadLines` on the generated client, same shape as `web/lib/analysis/api.ts` (401 gives `"signed-out"`, abort rethrows).
4. `web/lib/import/run-import.ts` (new): plan, fetch from Lichess, upload in one request. Deps injected for tests. Zero lines still uploads, so `last_synced_at` moves. A Lichess failure ends quietly. The next open retries with the same `since`.
5. `web/app/analyze-on-open.tsx`: run `runImport` first, then `runPending`. An import failure never blocks analysis. Show "Importing new games" while it runs. Rename nothing.
6. E2E: signed-in specs that load the home page (`web/e2e/guest-upload.spec.ts` and any other) route `https://lichess.org/api/games/user/**` to an empty body, so CI never calls the real Lichess.
7. Push, PR, CI green, /handoff.

### PR 3 `feat/browser-import-fallback`: shared limiter, prewarm import, nightly sync removed (about 330 changed lines without tests, about 120 of them deletions)
1. Tests first.
2. `api/src/premove/importer/limiter.py` (new): `LichessLimiter` protocol with `async with limiter.slot():`. `ValkeyLichessLimiter` on redis-py:
   - One key `lichess:slot`. Acquire is `SET NX PX 180000` with a random token. The lease covers the 60 s retry in `export_lines`.
   - Release runs one Lua script: if the token matches, set the key to `cooldown` with `PX 1000`. That gives a 1 s gap between any two exports, across all workers.
   - A `LichessRateLimited` inside the slot sets the cooldown to 60 s instead.
   - Acquire polls every 0.5 s for at most 10 minutes, then raises `LimiterBusy`. The prewarm then skips the import and still builds the session.
3. `api/src/premove/push/cues.py`: `prewarm` gains `client` and `limiter` arguments. Before the build it reads the user's Lichess account. When `last_synced_at` is null or older than one day, it runs `sync_account` in its own transaction inside `limiter.slot()`. Export errors, `LimiterBusy` and HTTP errors log the error class and the user id only, never the username. The build always runs.
4. `workers/src/premove_workers/tasks.py`: `WorkerResources` builds the export client and the limiter on first use, and closes them. `prewarm_session` passes them. Delete `nightly_sync`, `NIGHTLY_SYNC_CRON` and its registration.
5. `api/src/premove/jobs/names.py`: delete `NIGHTLY_SYNC`. `api/src/premove/importer/sync.py`: delete `sync_all`, `SyncSummary`, `ACCOUNT_PAUSE_S`, `Connect` moves to `premove/db/engine.py` (cues imports it).
6. `.github/workflows/ci.yml`: add a `valkey/valkey:9` service to the `python` job, as the e2e job has. Decision 3.
7. Push, PR, CI green, /handoff.

### PR 4 `feat/browser-import-guest`: guest attempts become rows (about 300 lines without tests)
1. Tests first.
2. Migration `api/migrations/versions/<rev>_guest_sessions.py` (docs/how-to/add-a-migration.md): add `sessions.guest_upload_id uuid NULL REFERENCES guest_uploads(id) ON DELETE CASCADE UNIQUE`. Replace the unique `(user_id, scheduled_for)` with unique `(user_id, scheduled_for, guest_upload_id) NULLS NOT DISTINCT`. Daily rows keep one per day. A guest row may share its day. The leading columns still serve the history range query in `sessions/store.py`. Strip CR and ruff format the file.
3. `api/src/premove/db/models.py`: the column and constraint, with `postgresql_nulls_not_distinct=True`. Update the `GuestUpload` docstring.
4. `api/src/premove/sessions/store.py` and `sessions/today.py`: the conflict target adds `guest_upload_id`. Today reads add `guest_upload_id IS NULL`.
5. `api/src/premove/sessions/guest.py` (new): `convert_guest_uploads(conn, user_id)`.
   - Picks the user's uploads with attempts and no guest session.
   - Matches each attempt's `game_id` to the user's `games.provider_game_id`. Attempts with no stored game drop.
   - Inserts `user_game` items with `ON CONFLICT DO NOTHING` on `ix_items_user_game_move`, then reads the ids back.
   - Inserts one `completed` session: `scheduled_for` is the upload's local day in `users.timezone` (UTC when unreadable), `completed_at` is the upload time, `item_ids` and `item_roles` in attempt order. `ON CONFLICT (guest_upload_id) DO NOTHING`. A conflict means another request converted it, so it stops.
   - Inserts the attempts with `ON CONFLICT (session_id, item_id) DO NOTHING`. The close attempt replays the warm-up item, so only the first counts, as on the server.
   - An upload with no matching game is left for the next import.
6. Call it at the end of `POST /games/import` (`games/imports.py`) and of `POST /guest-upload` (`profile/router.py`). Whichever lands second converts. A race where neither sees the other converts on the next open.
7. Push, PR, CI green, /handoff.

## Files to create or change
- PR 1: `api/src/premove/importer/sync.py`, `api/src/premove/importer/store.py`, `api/src/premove/games/imports.py` (new), `api/src/premove/games/schemas.py`, `api/src/premove/main.py`, `openapi.json` and `packages/api-client` generated types, tests `api/tests/test_games_import.py` (new), `api/tests/test_sync.py`, `api/tests/test_game_store.py`.
- PR 2: `web/lib/lichess/games.ts`, `web/lib/import/api.ts` (new), `web/lib/import/run-import.ts` (new), `web/app/analyze-on-open.tsx`, tests `web/lib/import/*.test.ts` (new), `web/lib/lichess/games.test.ts` (new or extended), `web/app/page.test.tsx`, `web/e2e/guest-upload.spec.ts`.
- PR 3: `api/src/premove/importer/limiter.py` (new), `api/src/premove/push/cues.py`, `api/src/premove/importer/sync.py`, `api/src/premove/jobs/names.py`, `api/src/premove/db/engine.py`, `workers/src/premove_workers/tasks.py`, `.github/workflows/ci.yml`, tests `api/tests/test_lichess_limiter.py` (new), `api/tests/test_push_cues.py`, `api/tests/test_sync.py`, `workers/tests/test_tasks.py`.
- PR 4: migration (new), `api/src/premove/db/models.py`, `api/src/premove/sessions/guest.py` (new), `api/src/premove/sessions/store.py`, `api/src/premove/sessions/today.py`, `api/src/premove/games/imports.py`, `api/src/premove/profile/router.py`, tests `api/tests/test_guest_convert.py` (new), `api/tests/test_migrations.py`, `api/tests/test_schema_training.py`.

## Tests (written first for chess logic)
- PR 1, `test_games_import.py`: 401 without a session. 404 with no Lichess account. GET gives null `since_ms` and max 100 first, then `last_synced_at - 24 h` and 200. POST stores games and export lines and moves `last_synced_at`. **A second POST of the same lines stores nothing new** (`new_games == 0`). A line for another player, bad JSON and an unfinished game count as skipped. 201 lines gives 422. A line over 64 KiB gives 422. A body over 8 MiB gives 413. An empty list gives 201 and moves `last_synced_at`. A forged line for a game another user stored does not change that user's export (Decision 1). Imported games show in `GET /games/pending`.
- PR 1, `test_sync.py`: existing `sync_account` tests pass unchanged through `import_lines`.
- PR 2, vitest: `exportUrl` with and without `since`. `fetchLines` drops blank lines and maps 404 and 429. `runImport` with fakes: success uploads once; zero lines still uploads; a Lichess failure skips the upload; 401 ends `signed-out`; abort stops. `AnalyzeOnOpen` runs the import before `runPending`, and runs `runPending` after an import failure.
- PR 3, `test_lichess_limiter.py` (real Valkey): two slots never overlap. A second acquire waits for release plus the 1 s cooldown. A token mismatch never frees another holder's slot. A rate limit sets a 60 s cooldown. A timeout raises `LimiterBusy`. Sleeps and clock injected, so the suite runs in seconds.
- PR 3, `test_push_cues.py`: prewarm imports when `last_synced_at` is null or over a day old. It skips the import when under a day. Export failure and `LimiterBusy` still build the session. A mocked Lichess counts requests.
- PR 3, `test_tasks.py`: registered task names no longer include the nightly sync. Only `CUE_TICK` has a cron label.
- PR 4, `test_guest_convert.py`: **a guest upload's attempts become rows once**: a second call adds nothing. Attempts without a stored game drop. A known item row is reused. The close attempt does not add a second attempt. The guest session does not block today's session on the same day, and `GET /sessions/today` never returns it. Conversion from the import endpoint and from the guest upload both work. A refused (422) guest upload never converts. Unreadable timezone falls back to UTC.
- PR 4, `test_migrations.py`: upgrade and downgrade round-trip. Downgrade deletes guest sessions first, so the old unique constraint can return.

## Done means (each check has a command and its expected result)
- API (from the repo root): `uv run pytest api/tests -q --tb=short -p no:cacheprovider --basetemp "$CLAUDE_JOB_DIR/tmp/pt"` passes. Only touched files locally if RAM is low. CI runs the rest.
- `uv run mypy api/src workers/src` gives no errors. `uv run ruff check .` and `uv run ruff format --check .` are clean.
- Workers: `uv run pytest workers/tests -q --tb=short -p no:cacheprovider` passes.
- Web (PR 2): `npm --workspace web run test -- lib/import lib/lichess app/page.test.tsx` passes. `npm --workspace web run typecheck`, `lint` and `format:check` pass.
- PR 1: `git diff --exit-code openapi.json packages/api-client` after regeneration shows no drift in CI.
- PR 3: `grep -rn "nightly_sync\|NIGHTLY_SYNC\|sync_all" api workers` prints nothing.
- Each PR: CI green on GitHub, read from `gh pr checks <branch>`.

## Docs (what this change updates)
- `docs/product/phase-d-decisions.md`: "D3 follow-up done" notes per part, as D3 has. The "Nightly sync" section points to the new notes. The D3 follow-up row keeps its text.
- `ARCHITECTURE.md`: `importer` row names `import_lines`, `limiter.py` and the prewarm fallback. Drop "nightly sync". `games` row names `imports.py`.
- `docs/product/coach-and-scale-design.md` 5.3: one line "Built Dec 2026" with PR links, after each lands.
- `docs/reference/glossary.md`: "browser import" and "fallback import" if not present.
- Docstrings: `store.py` key rule, `GuestUpload`, `sessions.guest_upload_id`.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Store key for raw lines.** Browser lines come from the user, so a user could upload a forged line. Today the store keeps one copy per Lichess game for all our users, first upload wins. A forger who played one of our users could replace that user's moves.
   - Options: (a) key per account `lichess/{account_id}/{game_id}`; (b) keep the shared key and trust browser lines; (c) shared key for server imports, per-account key for browser lines.
   - Recommendation: (a). A forger then fools only themselves. The cost is a second copy for games between two of our users, which is rare. It drops one line of the D3 design ("stored once").
2. **Guest session row.** Attempts need a session (FK). The user often plays the guest session and today's session on the same day, and `sessions` allows one row per day.
   - Options: (a) `sessions.guest_upload_id` with a `NULLS NOT DISTINCT` unique, as in PR 4; (b) put guest attempts into today's session row; (c) give the guest row a made-up date.
   - Recommendation: (a). The guest session stays a real, completed session. It counts as activity and as seen items. Today's session stays untouched. (b) mixes two sessions, (c) lies about dates.
   - Side effect: a guest session completed on the cue day suppresses that day's reminder, as any completed session does. Recommended: accept.
3. **Valkey in Python CI.** The limiter's safety lives in Valkey commands and one Lua script. A fake would test the fake.
   - Recommendation: add the Valkey service to the `python` CI job (about 10 lines, same image as e2e). Locally the tests skip when Valkey is down, and fail instead when `CI=true`.
4. **Where the browser import runs.** The push opens `/session`, not the home page.
   - Options: (a) home page only, next to analysis, as D3 part 4; (b) also on `/session`, import only, no engine.
   - Recommendation: (a) for now. New games need browser analysis, which runs only on the home page, so importing on `/session` gains little. The server fallback covers reminded users who skip the home page for a day.
5. **Cap per browser import.** Recommendation: 100 games on the first import (as the server), 200 later, one request. A user with over 200 games since the last import loses the oldest ones in that window. Accept: training needs recent games.

## Risks and things out of scope
- Fallback value is limited. The fallback imports games, but analysis still needs the browser. The prewarmed session therefore uses yesterday's analysis. The import saves the next open one Lichess call and keeps games current for later weekly jobs. This follows decision 2 as accepted. Flagged for Cowork.
- Trust: browser lines are user data. They can fake their own games. `game_row` and the later replay in the analysis upload reject malformed ones. Decision 1 limits the harm to the forger.
- Limiter wait: prewarm jobs wait up to 10 minutes in the worker. Taskiq runs async tasks concurrently, so waiting jobs cost little. At about 3 s per export, one tick handles about 300 fallback imports. Enough before stage 1.
- Lease expiry: an export longer than 180 s could overlap another. The 60 s retry plus a 100-game stream stays far below that.
- A leftover `premove.nightly_sync` message in the Valkey stream after deploy logs "unknown task" once. No action.
- The browser `fetchGames` for the guest report stays as it is.
- Out of scope: Lichess calls in sign-in (one per user action, not exports), the R2 store, `/session` import, deleting the `guest_uploads.attempts` JSONB (kept as the raw record), per-timezone anything.
- Laptop: PR 3 and PR 4 tests need Postgres and Valkey in Docker. Shrish quits the Claude desktop app first.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. The limiter uses redis-py (already in `api/pyproject.toml`, MIT) against the existing Valkey. The CI Valkey service (Decision 3) is the image already used by the e2e job, not a new service in the stack.

## Review (Cowork, 2026-12-01)

Verdict: approve with 3 required changes and one decision that changes an accepted design. Checklist items 1 to 7 and 9 to 11 pass. Item 8 (size) passes with four sequential PRs. No new dependency.

### Required changes

1. Import and analyze where the daily loop actually starts. The push opens `/session` (`REMINDER` url in `push/cues.py`). `AnalyzeOnOpen` runs only on the home page (`web/app/page.tsx`). A player who opens the app only from the reminder would never import or analyze new games, so their sessions would never use recent games.
   - Decision 4 becomes (b), extended. On `/session`, run the browser import on open (no engine). After the end screen shows, run `runPending` for pending games, when the engine is free.
   - Add this to PR 2. Tests: `/session` runs the import on open, and the end screen starts the pending analysis once. An import or analysis failure never blocks the session or the end screen.
2. Throttle `POST /games/import` on the server. Every home or session open triggers an import, and a script could post 8 MiB bodies in a loop.
   - Refuse with 429 when the account's `last_synced_at` is under 5 minutes old. Use a named constant.
   - `GET /games/import` returns the same answer, so the browser skips the Lichess call too. The web treats 429 as a quiet skip.
   - Tests: a second import within 5 minutes gets 429 and stores nothing. After 5 minutes it works.
3. Test the key change against existing rows. The `games` unique constraint on `(linked_account_id, provider_game_id)` already stops duplicate game rows. A game imported earlier under the shared key and uploaded again from the browser would write one extra raw-lines row under the new key, which nothing points to. Add a test that this creates no second `games` row. Skip the raw-lines write for games that already exist, or log the orphan as accepted.

### Decision for Shrish: keep or drop the server fallback (PR 3)

The plan's own risk note says the fallback has little value. Analysis runs only in the browser (fixed decision), so a server import adds games that stay unanalyzed until the player opens the app. A prewarmed session cannot use them. With change 1, every app open imports and analyzes anyway.

- Option A, recommended: drop the fallback and the limiter for now. PR 3 becomes only the removal of the nightly sync, after PR 2 lands. Decision 3 (Valkey in Python CI) is no longer needed. Record in `coach-and-scale-design.md` 5.3 that the server fallback waits until server-side analysis exists. That follows the CLAUDE.md rule of no code for later needs.
- Option B: build PR 3 as planned. If so, change the limiter wait from 10 minutes to at most 5 seconds. Prewarm and reminder tasks share the worker, so long waits could delay reminders. Count skipped imports in the tick log.

### Other decisions
1. Per-account store key: agree with (a).
2. Guest session row with `guest_upload_id` and a `NULLS NOT DISTINCT` unique: agree. The side effects are fine: a guest session suppresses that day's reminder and makes the user active under the 14-day rule.
3. Valkey in Python CI: needed only with option B.
4. Where the import runs: replaced by required change 1.
5. Caps of 100 and 200: agree.

### Order of PRs with option A
1. `feat/browser-import-api`: endpoint, throttle (change 2), key test (change 3).
2. `feat/browser-import-web`: home and `/session` import, end-screen analysis (change 1).
3. `feat/remove-nightly-sync`: delete `nightly_sync`, `sync_all` and the cron. Docs note on the deferred fallback.
4. `feat/browser-import-guest`: guest attempts as rows.

### Shrish's decision (2026-12-01)
- Option A: drop the server fallback and the limiter for now. Follow the option A order of PRs above. Decision 3 (Valkey in Python CI) is not needed. PR 3 records the deferred fallback in `coach-and-scale-design.md` 5.3 and adds a dated line to `design-notes.md`.
