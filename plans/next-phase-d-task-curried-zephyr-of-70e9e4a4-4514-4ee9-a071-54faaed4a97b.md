# D2 part 1: compose memory limits, training settings table and API

- Status: done (Nov 23). PR #67, CI green.
- Session: D2 part 1 (Phase D row D2, `docs/product/phase-d-decisions.md`)
- Task: compose memory limits, design-notes date fix, `training_settings` table, `GET` and `PUT /training-settings`
- Branch: feat/setup-flow
- Date: 2026-11-23

## Context
- Phase E closed on Nov 22 (PR #66). Phase D continues at D2: setup screens for cue time, length, weekly target and timezone.
- D2 is about 600 changed lines in full. The size rule splits it like D1: part 1 is the API, part 2 is the web screens and Playwright.
- The D2 row says "`plans` rows". Schema v1 `plans` is the weekly hidden plan (`week_start` must be a Monday). Setup values outlive a week, so they need their own row. See decision 1.
- Docker is back (Desktop 4.100, WSL capped at 3 GB). The API DB tests need Postgres. `compose.yaml` has no memory limits yet (issues log line 126).
- `users.timezone` already exists with an "API validates it" comment. Part 1 adds that validation.

## Goal
- A signed-in user can save and read cue time, session length, weekly target and timezone through the API. Values persist in Postgres.

## Steps (in order, with file paths)
1. `git checkout main; git pull; git checkout -b feat/setup-flow`.
2. Commit 1, housekeeping. Docker runs from here to step 10. Start with `docker info`. If it fails, stop and tell Shrish. Then `docker compose up -d` and `uv run alembic upgrade head` on the new empty volume, before any test or autogenerate. HANDOFF records that the local database was rebuilt from migrations.
   - `compose.yaml`: add `mem_limit` to every service. Values from issues log line 126: postgres 512m, valkey 128m, api 512m, worker 512m, web 1g. Daily dev (postgres plus valkey) then caps at 640 MB.
   - `docs/product/design-notes.md` lines 175 to 178: convert ISO dates to the file's "(Mon DD)" form, for example "- (Nov 12) E2b: theme classifier v1 ...". Line 244 "(Nov 22)" is already last in date order in its block, so it stays. No other changes to the file.
   - `docs/process/issues-log.md` line 126: status answered, "D2 added the limits".
   - Check: `docker compose config --quiet`, then `docker compose up -d postgres` and `docker stats --no-stream` shows the 512 MiB limit.
3. Tests first (commit 2 holds tests and code together, tests written and run red first):
   - `api/tests/test_schema_training_settings.py`: constraint tests on the real database.
   - `api/tests/test_training_settings.py`: route tests with httpx ASGITransport and the rollback connection (lesson in CLAUDE.md).
4. Model: `api/src/premove/db/models.py` adds `TrainingSettings`, table `training_settings`:
   - `user_id` uuid PK, FK `users.id` ON DELETE CASCADE. One row per user.
   - `cue_time` `time` without zone. Local time in `users.timezone`. D6 reads it for the 15-minute push window.
   - `session_minutes` smallint, CHECK `IN (5, 10)` (design-research: "5 or 10 minutes, honor it exactly").
   - `weekly_target` smallint, CHECK `BETWEEN 1 AND 7`. The UI offers 3, 4 and 5 (user journey). The wider DB range avoids a migration if the choices change.
   - `updated_at` timestamptz, default now().
5. Migration: follow `docs/how-to/add-a-migration.md`. `uv run alembic revision --autogenerate -m "training settings"`, add CHECKs by hand, strip CR with sed, `uv run ruff format`, then `uvx pre-commit run --files <new file>`, round trip `downgrade -1` then `upgrade head`.
6. Routes: new file `api/src/premove/profile/training_settings.py` with its own `APIRouter(route_class=LimitedBodyRoute)`, reusing `LimitedBodyRoute` from `profile/router.py`. Add it to `MODULE_ROUTERS` in `api/src/premove/main.py`, so it sits behind `require_user` (ADR 0005).
   - `GET /training-settings` returns `TrainingSettingsOut` (`cue_time` "HH:MM", `session_minutes`, `weekly_target`, `timezone`). 404 "Setup not done" when no row exists. Part 2 sends the user to setup on 404.
   - `PUT /training-settings` takes `TrainingSettingsIn` (same four fields, `extra="forbid"`). One transaction: upsert the row with `INSERT ... ON CONFLICT (user_id) DO UPDATE`, and set `users.timezone`. Returns the saved values with 200.
   - Timezone check: `name in zoneinfo.available_timezones()` (cached once). Rejects "localtime", paths and empty strings with 422.
7. `api/pyproject.toml`: add `tzdata`. `uv lock` (already in the lock through pandas, so no new download). Reason below.
8. Regenerate the client: follow `docs/how-to/regenerate-the-api-client.md` (`openapi.json` and `schema.d.ts`). Generated lines do not count toward the size rule.
9. Docs (commit 3): `docs/reference/schema-v1.md` table entry, `ARCHITECTURE.md` profile row, `docs/reference/glossary.md` "Training settings", `docs/product/phase-d-decisions.md`: the D2 row names `training_settings` instead of "`plans` rows", plus a "D2 part 1 done" line. `docs/product/design-notes.md`: one "(Nov 23)" line after line 244: setup values live in `training_settings`, not `plans`, with the reason.
10. `docker compose stop`. Push `feat/setup-flow`, open the PR "Session D2 part 1: training settings table and API", confirm CI is green, run /handoff.

## Files to create or change
- `compose.yaml`
- `docs/product/design-notes.md` (lines 175 to 178 only)
- `docs/process/issues-log.md` (line 126 status, plus this session's issue lines)
- `api/src/premove/db/models.py`
- `api/migrations/versions/<rev>_training_settings.py` (new)
- `api/src/premove/profile/training_settings.py` (new)
- `api/src/premove/main.py` (one import, one list entry)
- `api/pyproject.toml`, `uv.lock`
- `api/tests/test_schema_training_settings.py` (new), `api/tests/test_training_settings.py` (new)
- `packages/api-client` generated files: `openapi.json`, `schema.d.ts`
- `docs/reference/schema-v1.md`, `ARCHITECTURE.md`, `docs/reference/glossary.md`, `docs/product/phase-d-decisions.md`
- Estimate: about 330 hand-written lines.

## Tests (written first)
- Schema: `session_minutes` 7 fails, `weekly_target` 0 and 8 fail, a second row for the same user fails, deleting the user deletes the row.
- Routes:
  - GET before setup returns 404.
  - PUT then GET returns the same values, and `users.timezone` changes.
  - A second PUT updates in place (still one row).
  - `weekly_target` 0 and 8 return 422. `cue_time` with seconds ("07:30:15") returns 422: the API takes "HH:MM" only, stated in the route docstring.
  - Bad timezone ("Mars/Base", "localtime", "") returns 422. `session_minutes` 7 returns 422. `cue_time` "25:00" returns 422. An extra field returns 422.
  - User A's PUT never changes user B's row.
  - No cookie returns 401. `test_auth.py` already checks every non-public route needs auth, so the new routes are covered with no edit.
  - A PUT without Content-Length returns 411 (LimitedBodyRoute reuse).

## Done means (each check has a command and its expected result)
- `docker compose config --quiet` exits 0. `docker stats --no-stream` shows postgres at 512 MiB limit.
- `uv run pytest api/tests -q --tb=short --basetemp=<job tmp>/pytest`: all pass, new tests included.
- `uv run alembic downgrade -1; uv run alembic upgrade head`: both exit 0.
- `uv run ruff check api` and `uv run mypy api/src api/tests`: clean.
- Client regen per the how-to gives no diff after commit. CI `web` drift check green.
- `grep -n "^- 2026-" docs/product/design-notes.md`: no output.
- CI green on the PR.

## Docs
- Docstrings on the model, both routes and both Pydantic models (ruff `D`).
- `docs/reference/schema-v1.md`, `ARCHITECTURE.md`, glossary, phase-d-decisions D2 line.
- No ADR. The table is a small schema addition inside an existing module.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Where setup values live.
   - A: a new `training_settings` table, one row per user (recommended). `plans` stays the weekly hidden plan that D4 writes. Setup values do not change weekly.
   - B: columns on `plans`. Each Monday's plan would copy them, and a new user has no plan row until D4 runs.
   - C: columns on `users`. Works, but mixes account and training data.
2. The cue is a time only (recommended). The growth doc's "After X, I do my session" text needs a free-text field and moderation thought. Push in D6 needs only the time. Text can come later.
3. Split D2 in two sessions (recommended). Part 1 here is the API. Part 2 (`feat/setup-flow-web`, after part 1 merges): `/setup` page, timezone prefilled from the browser, home page link, Vitest helper tests, Playwright "values survive a reload".

## Risks and things out of scope
- Out of scope: all web code and Playwright (part 2), pushes (D6), creating `plans` rows (D4), a text cue.
- Docker and the Claude desktop app must not run together. Shrish quits the app before step 2's Docker check.
- The OAuth callback still redirects to `/`. Part 2 decides where a new user lands.
- `weekly_target` 1 to 7 in the DB is wider than the UI. The API accepts the DB range. Part 2 offers 3 to 5.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `tzdata` in `api/pyproject.toml` (Apache-2.0). Python's `zoneinfo` has no time zone data on Windows, and the slim API image may lack `/usr/share/zoneinfo`. Today it reaches the API only through the `ml` member's pandas, and the API image installs `premove-api` alone. Already in `uv.lock`.
- No new service or top-level folder.

## Review (Cowork, 2026-11-23)

Verdict: approved with changes. Checklist items 1 to 11 pass. The split matches D1. Decision 1 is a sound reading of schema v1, since `plans` is weekly. `tzdata` has a reason, a license and a "why not existing tools". Auth comes from `MODULE_ROUTERS` and `test_auth.py`.

### Required changes
1. Docker runs from step 2 to step 10, not only for the step 2 check. Shrish starts Docker Desktop and quits the Claude desktop app before the session. Step 2 starts with `docker info`. If it fails, stop and tell Shrish. Step 10 runs `docker compose stop`.
2. The Postgres volume is new after the laptop reinstall. After `docker compose up -d`, run `uv run alembic upgrade head` on the empty database before any test or autogenerate. Record in HANDOFF that the local database was rebuilt from migrations.
3. The D2 row in `phase-d-decisions.md` says "`plans` rows". Change it to name the `training_settings` table. Add one dated line to `docs/product/design-notes.md` in the file's "(Mon DD)" form, after line 244: setup values live in `training_settings`, not `plans`, with the reason. The project rule asks for a design-notes line when a decision changes. The earlier "no other changes" applied to the date fix only.
4. Migration: Alembic autogenerate writes CRLF (CLAUDE.md lesson). Strip CR, then `ruff format`, before the pre-commit run.
5. Route tests: add `weekly_target` 0 and 8 returning 422, and a `cue_time` with seconds ("07:30:15") returning 422 or normalized to "07:30". Pick one, test it and state it in the route docstring.

### Decisions
1. Accepted A: a new `training_settings` table, one row per user.
2. Accepted: the cue is a time only. A text cue waits for a later session.
3. Accepted: split D2. Part 2 (`feat/setup-flow-web`) starts after part 1 merges.
