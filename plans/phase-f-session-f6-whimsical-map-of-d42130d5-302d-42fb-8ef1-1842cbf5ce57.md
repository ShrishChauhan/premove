# F6 Privacy: 18+ sign-in gate, account deletion, data export, privacy page

- Status: in progress. PR 1 done (steps 1 to 15, PR #126). PR 2 in progress (`feat/privacy-delete`). PR 3 not started
- Session: F6 (docs/product/phase-f-decisions.md, Session plan row F6)
- Task: privacy page, account deletion, data export, the 18+ checkbox and `age_confirmed_at`
- Branch: `feat/privacy` for PR 1. PR 2 and PR 3 each branch from main after the previous one merges.
- Date: 2026-12-02

## Context
- HANDOFF: F5 PR 2 (#125) is merged (main is at dbc31d5). No failing tests. Next step is F6.
- Phase F decision 5 sets an 18+ rule for the soft launch. The rule is a "I am 18 or older" checkbox that starts unticked. Sign-in stays disabled until it is ticked. The API stores `users.age_confirmed_at`.
- The Chess.com email promised that players can delete their data. DPDP needs erasure and access. F6 builds deletion, export and a privacy page.
- F6 exit check: API tests cover deletion of every user table. Sign-in stays disabled until the box is ticked.

## Size and split (decided up front)
#120 to #125 ran 420 to 610 changed lines each. F6 has about 600 source lines and 500 test lines. Three PRs, each under 400 source lines:

| PR | Branch | Scope | Est. source / tests |
|---|---|---|---|
| 1 | `feat/privacy` | 18+ gate: migration, OAuth start check, `age_confirmed_at`, one `SignIn` web component replacing 7 links, landing 18+ line | ~150 / ~200 |
| 2 | `feat/privacy-delete` | API: `privacy` module with the table map, `POST /me/delete`, `GET /me/export`, API client | ~230 / ~280 |
| 3 | `feat/privacy-page` | Web: `/privacy` page, `/account` page (export link, delete form), deleted notice, device data clear | ~250 / ~120 |

This plan details PR 1 in full and fixes the design of PR 2 and PR 3. PR 2 and PR 3 each get a short /pickup plan that points back here.

## User tables, listed from `api/src/premove/db/models.py`
21 tables in `Base.metadata`. How each one is removed on deletion:

| Table | Owner link | Removed by |
|---|---|---|
| users | the row | explicit `DELETE FROM users WHERE id = :id` |
| auth_sessions | user_id FK CASCADE | cascade |
| guest_uploads | user_id FK CASCADE | cascade |
| linked_accounts | user_id FK CASCADE | cascade |
| games | linked_account_id FK CASCADE | cascade, two hops |
| move_analysis | game_id FK CASCADE | cascade, three hops |
| items (source = user_game) | origin_game_id FK CASCADE | cascade from games |
| plans | user_id FK CASCADE | cascade |
| training_settings | user_id FK CASCADE | cascade |
| sessions | user_id FK CASCADE | cascade |
| attempts | (session_id, user_id) FK CASCADE, item_id FK CASCADE | cascade |
| user_concepts | user_id FK CASCADE | cascade |
| user_focus | user_id FK CASCADE | cascade |
| skill_mastery | user_id FK CASCADE | cascade |
| events | user_id FK CASCADE | cascade |
| push_subscriptions | user_id FK CASCADE | cascade |
| auth_tokens | email, no FK (table unused today) | explicit delete by the user's email, when set |
| game_exports | games.game_key, no FK, shared by two users who played each other | explicit delete of the user's keys that no remaining `games` row uses |
| items (source = lichess_puzzle) | none, shared puzzle rows | kept |
| eval_cache | none, positions only | kept |
| lichess_puzzles, concepts | none, reference data | kept |

Outside Postgres:
- Valkey `session-today:{user_id}`: dropped through `TodayCache.drop`.
- Valkey `rl:{user_id}:*` (60 s) and `coach:user:{user_id}:{day}` (2 days) hold counts only. They expire on their own.
- Lichess: we store no Lichess token, so nothing to revoke.
- Backups (F9), Sentry (F9) and PostHog (F10) do not exist yet. Their sessions must honour deletion. PR 3's privacy page states the backup window.

The table map lives in code (`premove/privacy/tables.py`, PR 2). A guard test fails when a new table is not classified as user or shared.

## Goal
- PR 1: nobody signs in without ticking "I am 18 or older". The API refuses an unticked start and records `age_confirmed_at`.
- PR 2: a signed-in user deletes every row tied to them, and downloads their data as JSON.
- PR 3: a privacy page, and an account page that reaches export and deletion.

## Steps (PR 1, in order, with file paths)
1. Check the plan file has a Cowork Review section, then `git switch main && git pull --ff-only && git switch -c feat/privacy`.
2. Tests first (API), in `api/tests/test_oauth.py`:
   - `test_start_without_age_confirmation_redirects_home`: `GET /auth/lichess/start` gives 302 to `{app_url}/?signin=age` and sets no OAuth cookie.
   - `test_start_with_age_confirmation_redirects_to_lichess`: `?age_confirmed=true` keeps today's behaviour.
   - `test_callback_sets_age_confirmed_at`: a new user gets `age_confirmed_at` near now.
   - `test_second_sign_in_keeps_first_age_confirmed_at`: the value does not move on later sign-ins (see Decision 4).
   - Existing start and callback tests pass `age_confirmed=true` through their helper.
3. Tests first (schema), in `api/tests/test_schema_accounts.py`: `test_user_age_confirmed_at_defaults_to_null`.
4. Model: add `age_confirmed_at: Mapped[datetime | None]` to `User` in `api/src/premove/db/models.py`, with a one-line comment.
5. Migration: `cd api && uv run alembic revision --autogenerate -m "users age confirmed at"`. Strip CR, run `ruff format`. One nullable column, no backfill. Existing users stay NULL until their next sign-in. `test_models_match_migration` and the round-trip test cover it.
6. `api/src/premove/auth/oauth.py`:
   - `start` takes `age_confirmed: bool = False`. False: redirect to `{app_url}/?signin=age`, set no cookie.
   - `callback` runs `UPDATE users SET age_confirmed_at = now() WHERE id = :id AND age_confirmed_at IS NULL` after `link_account`. Every callback came from a start that passed the check, because the state cookie is set only there.
   - Docstrings say so, since they feed openapi.json.
7. Regenerate the API client (`uv run python -m premove.openapi_export` and the client script named in docs/how-to). Commit it only if it changes. The start route is a redirect, so it likely does not.
8. Tests first (web), `web/app/sign-in.test.tsx`: the button is disabled at first, enabled after ticking, the box starts unticked, and the form GETs `/api/auth/lichess/start` with `age_confirmed=true`. A custom label renders.
9. Web component `web/app/sign-in.tsx` (client component): a `<form method="get" action="/api/auth/lichess/start">` with a checkbox `name="age_confirmed" value="true"` labelled "I am 18 or older" and a submit button "Sign in with Lichess" (label prop). `disabled` until ticked. Plain Tailwind classes, as today. The form is a full page load, like the old link.
10. Replace the 7 sign-in links with `<SignIn />`: `web/app/page.tsx`, `web/app/setup/page.tsx`, `web/app/session/session-run.tsx` (2, one with the "to save this session" label), `web/app/session/session-client.tsx`, `web/app/collection/collection-client.tsx`, `web/app/focus/focus-client.tsx`. Remove the `SIGN_IN` export once nothing uses it.
11. `web/app/page.tsx`: show "Confirm you are 18 or older to sign in." when `signin=age` (test id `signin-age`). Add one landing line: "Premove is for players 18 and older."
12. Update unit tests that look for the link: `web/app/page.test.tsx`, `collection-client.test.tsx`, `focus-client.test.tsx`, `session-client.test.tsx`, and any session-run test. They now find the button and checkbox.
13. Update e2e specs to tick the box and click the button: `web/e2e/sign-in.spec.ts`, `setup.spec.ts`, `guest-upload.spec.ts`, `guest-session.spec.ts`. Add one check to `sign-in.spec.ts`: the button is disabled before the tick.
14. Docs (see Docs). Run the checks in Done means.
15. Stage named paths only (`git add <each path>`). Commit. Push `feat/privacy`. Open the PR with `gh pr create`. Confirm CI is green. Run /handoff.

## Files to create or change (PR 1)
- Create: `api/migrations/versions/<rev>_users_age_confirmed_at.py`, `web/app/sign-in.tsx`, `web/app/sign-in.test.tsx`
- Change: `api/src/premove/db/models.py`, `api/src/premove/auth/oauth.py`, `api/tests/test_oauth.py`, `api/tests/test_schema_accounts.py`
- Change: `web/app/page.tsx`, `web/app/setup/page.tsx`, `web/app/session/session-run.tsx`, `web/app/session/session-client.tsx`, `web/app/collection/collection-client.tsx`, `web/app/focus/focus-client.tsx`, and their tests
- Change: `web/e2e/sign-in.spec.ts`, `setup.spec.ts`, `guest-upload.spec.ts`, `guest-session.spec.ts`
- Docs: `ARCHITECTURE.md` (sign-in line), `docs/reference/glossary.md` (`age_confirmed_at`, age gate), schema doc if one lists users columns

## PR 2 design (`feat/privacy-delete`, own /pickup after PR 1 merges)
- New module `api/src/premove/privacy/` (`__init__.py`, `tables.py`, `router.py`), added to `MODULE_ROUTERS` in `main.py`. Follows docs/how-to add-a-module.
- `tables.py`: `USER_TABLES`, a map from table name to an owner filter (a SQLAlchemy select of that table's rows for one user id). `SHARED_TABLES = {"eval_cache", "lichess_puzzles", "concepts"}`. `items` sits in the user map with `source = 'user_game'` and owner through games.
- `delete_user(db, user_id)`: read the user's email and game keys, `DELETE FROM users` (cascades do the rest), delete `auth_tokens` by email, delete unshared `game_exports` keys. One transaction, the request's.
- `POST /me/delete`: runs `delete_user`, drops the today cache, clears the session cookie, 303 to `{app_url}/?deleted=1`. Same form-post shape as sign-out. SameSite=Lax blocks a cross-site post.
- `GET /me/export`: JSON with one key per user table, `Content-Disposition: attachment; filename=premove-export-<date>.json`. Leaves out secrets: `auth_sessions.token_hash`, `push_subscriptions.p256dh` and `auth`. Leaves out `move_analysis` and `game_exports` (Decision 2).
- Tests, `api/tests/test_privacy.py`:
  - `test_every_table_is_classified`: `USER_TABLES` and `SHARED_TABLES` are disjoint and their union equals `Base.metadata.tables`. A new table fails this test until someone classifies it.
  - `test_delete_removes_every_user_table`: seed users A and B with a row in every user table, delete A, then each owner filter counts 0 for A and B's counts are unchanged.
  - `test_delete_keeps_game_export_shared_with_another_user`, `test_delete_removes_auth_tokens_by_email`, `test_delete_drops_today_cache`, `test_delete_clears_cookie_and_redirects`, `test_delete_signed_out_is_401`.
  - `test_export_has_every_user_table`, `test_export_holds_no_secrets`, `test_export_holds_only_own_rows`, `test_export_signed_out_is_401`.
- Regenerate the API client.
- Docs: `docs/reference/data-deletion.md` (the table above), ARCHITECTURE.md, glossary.

## PR 3 design (`feat/privacy-page`, own /pickup after PR 2 merges)
- `web/app/privacy/page.tsx`: static page. What we store and why, the 18+ rule, device-only guest data, export and deletion, the backup window (Decision 6), contact. Plain language, writing rules apply. No legal claims.
- `web/app/account/page.tsx`: signed-in only. "Download my data" link to `/api/me/export`. Delete form: a checkbox "I understand this deletes my account and all my data" enables the button, which posts to `/api/me/delete`. No browser confirm dialog.
- `web/app/page.tsx`: links to Account and Privacy. On `?deleted=1`, show "Your account and data were deleted." and run a small client step that deletes the report IndexedDB database from `web/lib/report/store.ts`.
- Sign-in form links "Privacy" next to the checkbox.
- Tests: unit tests for the account page states and the delete form gate. E2E `web/e2e/account.spec.ts`: sign in, export downloads JSON, delete, back on home signed out with the notice.

## Tests (PR 1)
- API: the 4 new OAuth tests and 1 schema test above. Existing OAuth tests updated. Migration tests run unchanged.
- Web: `web/app/sign-in.test.tsx` (new), updated page, collection, focus and session tests. E2E specs updated (CI runs them).

## Done means (PR 1, each check has a command and its expected result)
- Postgres and Valkey up within the 3 GB limit: `docker compose up -d postgres valkey`. Stop them after: `docker compose stop`.
- `uv run pytest api/tests/test_oauth.py api/tests/test_schema_accounts.py api/tests/test_migrations.py -q --tb=short -p no:cacheprovider --basetemp "$CLAUDE_JOB_DIR/tmp/pt"` from the repo root: all pass.
- `uv run ruff check api && uv run ruff format --check api && uv run mypy api/src api/tests`: clean.
- `npm --workspace web run test`: all pass. `npm --workspace web run lint`, `typecheck`, `format:check`: clean.
- `git grep -n "auth/lichess/start" web/app web/lib`: only `web/app/sign-in.tsx` and its test.
- CI on the PR: all jobs green, Playwright included.

## Docs (PR 1)
- ARCHITECTURE.md: sign-in now goes through the `SignIn` form with the 18+ check.
- `docs/reference/glossary.md`: "age gate" and `age_confirmed_at`.
- Docstrings on `start` and `callback` (feed openapi.json).
- `docs/process/issues-log.md` only if something goes wrong.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Split F6 into 3 PRs (age gate, deletion and export API, web pages). Recommended: yes. The whole task is about 1,100 lines. Each part merges and tests on its own.
2. What the export holds. A: every user table except engine analysis (`move_analysis`) and raw Lichess game lines (`game_exports`). B: everything. Recommended: A. Those two are engine output and public Lichess games. They can reach tens of MB for an active player. The export keeps the game list with Lichess ids, so the user can fetch the games from Lichess. The privacy page says so.
3. Shared rows on deletion. Recommended: delete the user's raw game lines unless another user's game uses the same line. Keep `eval_cache`, puzzle items, puzzles and concepts. They hold positions and puzzles, not personal data.
4. `age_confirmed_at` value. A: the first confirmation, kept. B: overwritten at every sign-in. Recommended: A. It records when the user first confirmed. Every sign-in still needs the tick, so nobody skips it.
5. Delete confirmation. A: a checkbox enables the delete button. B: type "delete" into a box. Recommended: A. It matches the sign-in gate and needs no text parsing. SameSite cookies already block cross-site posts.
6. Backup window on the privacy page. Recommended: "Deleted data leaves our backups within 8 weeks", matching 14 daily and 8 weekly copies. F9 must keep that window.

## Risks and things out of scope
- An import or analysis job that runs during deletion fails its insert on the missing foreign key. It writes nothing back. Accepted; PR 2 notes it in the data-deletion doc.
- Users signed in before PR 1 keep `age_confirmed_at` NULL until they sign in again. Only test accounts exist today.
- The checkbox is self-declared. Verifiable parental consent and a legal check stay out of scope, as phase-f-decisions says.
- Out of scope: erasure after long inactivity (DPDP, 2027), backup purge (F9), Sentry and PostHog deletion (F9, F10), design styling (F2 to F4 restyle these screens).

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. PR 2 adds the `api/src/premove/privacy/` module inside the existing package, not a top-level folder.

## Review (Cowork, 2026-12-02)

Verdict: approved. Build PR 1 as written. One required change applies to PR 2.

### Decisions for Shrish
- Decision 1: three PRs. Agreed.
- Decision 2: export A, without `move_analysis` and `game_exports`. Agreed. Keep the Lichess game ids so the user can fetch the games.
- Decision 3: keep shared rows, delete raw game lines no other user needs. Agreed.
- Decision 4: keep the first `age_confirmed_at`. Agreed. Every sign-in still needs the tick.
- Decision 5: a checkbox enables the delete button. Agreed.
- Decision 6: "within 8 weeks" on the privacy page. Agreed. Add a line to the F9 row in phase-f-decisions.md so the backup retention cannot drift past it.

### Required change (PR 2)
1. `POST /me/delete` also checks the `Origin` header: it must equal `app_url`, else 403. SameSite=Lax blocks cross-site posts in current browsers, but deletion cannot be undone, so it gets a second check. A missing `Origin` also gets 403. Test both cases.

### Notes, not blocking
- PR 1: the classification table and the guard test in PR 2 are the strongest part of this plan. A new table cannot ship without a deletion rule.
- PR 1: a disabled button gives screen readers no reason. Link the checkbox to the button with `aria-describedby` on a short line: "Tick the box to sign in." Test that the description exists.
- PR 2: in `delete_user`, read the game keys before the user delete and remove unshared `game_exports` rows after it, in the same transaction. The plan says this. Keep the order in a test.
- PR 2: `docs/reference/data-deletion.md` should state that a job running during deletion fails on the missing key and writes nothing. The plan says this. Good.
