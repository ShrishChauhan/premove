# D6 web push: subscriptions, cue job and prewarm

- Status: done. Part 1 in PR #96. Part 2 replaced by `plans/d6-part-2-feat-web-push-cues-stateless-eclipse-of-52a0f306-7292-4cec-9a21-da4af4d81f65.md`.
- Session: D6
- Task: Web push reminder at the cue time, and a prewarm build of today's session before it
- Branch: part 1 `feat/web-push`, part 2 `feat/web-push-cues` (from main after part 1 merges)
- Date: 2026-11-29

## Context
- Last session finished D5 guest part 3 (PR #95). It waits on CI, Cowork review and merge.
- No known failing tests. The API pytest run and Playwright ran only in CI.
- Next row is D6 in `docs/product/phase-d-decisions.md`: VAPID keys, service worker, push permission after the first session, pywebpush sender, 15-minute cue job. The cue job also enqueues the prewarm build.
- `coach-and-scale-design.md` 5.2 step 2: the cue job enqueues one build per user about 30 minutes before the cue. Users without a cue get no build.
- What exists: `training_settings.cue_time` (local time in `users.timezone`), `today_session` in `api/src/premove/sessions/today.py`, the Valkey cache `sessions/cache.py` (`connect`, `put`), the Taskiq worker with a cron label (`workers/src/premove_workers/tasks.py`). No web manifest, no service worker, no push table.

## Goal
- A signed-in user who finishes a session can turn on reminders with one tap.
- At the cue time, in the user's timezone, the worker sends one web push per subscription.
- About 30 minutes before the cue, the worker builds and caches today's session for that user.
- No email. No reminder without push permission.

Size: about 1,200 changed lines without generated files. Two sequential PRs of about 600 each. Part 2 branches from main after part 1 merges. Never stacked.

## Steps (in order, with file paths)

### Part 1: `feat/web-push` (collect subscriptions, about 600 lines)
1. Wait until #95 is merged. `git switch main`, `git pull`, `git switch -c feat/web-push`.
2. Tests first: `api/tests/test_schema_push.py` and `api/tests/test_push_routes.py` (cases under Tests). Run them and see them fail.
3. Model `PushSubscription` in `api/src/premove/db/models.py`. Table `push_subscriptions`:
   - `id` uuidv7 pk, `user_id` FK users ON DELETE CASCADE, indexed.
   - `endpoint` text, unique. The push service URL identifies the browser.
   - `p256dh` text, `auth` text. The browser's encryption keys.
   - `last_cue_on` date, nullable. The local day of the last reminder. Part 2 claims sends with it.
   - `created_at`. Check: `endpoint LIKE 'https://%'`.
4. Migration `api/migrations/versions/<rev>_push_subscriptions.py` with `alembic revision --autogenerate -m "push subscriptions"`. Strip CR, then `ruff format` (lessons).
5. Settings in `api/src/premove/settings.py`: `vapid_public_key: str = "changeme"`, `vapid_private_key: str = "changeme"`, `vapid_subject: str = "mailto:changeme@example.com"`. A property `push_enabled` is false while either key is `changeme`.
6. `.env.example`: add `VAPID_PUBLIC_KEY=changeme`, `VAPID_PRIVATE_KEY=changeme`, `VAPID_SUBJECT=mailto:changeme@example.com` with a comment: push stays off until real keys go in before production.
7. New module `api/src/premove/push/` (`__init__.py`, `router.py`, `store.py`). Mounted in `protected` in `api/src/premove/main.py` before `include_router` copies it (lesson).
   - `GET /push/key`: returns `{public_key}`. 404 "Push is off" while `push_enabled` is false. The browser hides the prompt then.
   - `PUT /push/subscription`: body `{endpoint, keys: {p256dh, auth}}`, `extra="forbid"`, endpoint https and at most 1,024 chars, keys base64url and at most 128 chars. Upsert on `endpoint`: a known endpoint moves to the current user and takes the new keys. Returns 204.
   - Body limit through `LimitedBodyRoute` from `profile/router.py` (4 KB).
8. Regenerate `packages/api-client/openapi.json` and `src/schema.d.ts` with the existing script (`python -m premove.openapi_export`, then the client generate script).
9. Web tests first: `web/lib/push/push.test.ts`, `web/app/session/push-prompt.test.tsx`.
10. `web/public/sw.js`: plain JavaScript service worker. `push` event shows a notification from the JSON payload `{title, body, url}`. `notificationclick` focuses an open tab or opens `url` (default `/session`). No caching, no fetch handler.
11. `web/next.config.ts` `headers()`: `/sw.js` gets `Cache-Control: no-cache, no-store, must-revalidate` and `Service-Worker-Allowed: /`, so a new worker reaches users at once.
12. `web/app/manifest.ts` (Next built-in metadata route): name, `start_url: "/"`, `display: "standalone"`, colors, one icon `web/app/icon.svg`. iOS needs an installed home screen app to get push.
13. `web/lib/push/push.ts`:
    - `pushSupport()`: `"unsupported"` without `serviceWorker`, `PushManager` or `Notification` (for example iOS Safari outside the home screen). Otherwise the permission state.
    - `enablePush(fetch?)`: fetch `GET /push/key`, register `/sw.js`, `pushManager.subscribe({userVisibleOnly: true, applicationServerKey})`, then `PUT /push/subscription`. Returns `"on" | "denied" | "off" | "error"`.
    - `refreshPush(fetch?)`: when permission is already granted, re-subscribe and PUT again. Same endpoint means an upsert, so it is safe on every end screen.
14. `web/app/session/push-prompt.tsx` `PushPrompt`: on the end screen of `session-run.tsx`, signed-in only. Never on first load and never for guests.
    - Permission `default`: a button "Remind me at my cue time". The tap calls `enablePush` (iOS needs a tap).
    - Granted: calls `refreshPush` once and shows "Reminders are on".
    - Denied or unsupported or key 404: renders nothing.
15. Docs (list under Docs). Run the checks under "Done means".
16. Push `feat/web-push`, open the PR, confirm CI is green, run /handoff.

### Part 2: `feat/web-push-cues` (send and prewarm, about 600 lines)

Review changes for part 2 (Cowork, 2026-11-29). They override the steps and tests below where they differ.
- R4. Send at the first tick at or after the cue, never before. The reminder window is `(tick - 15 min, tick]`. A 19:30 IST cue is due in the 14:00 UTC tick, a 19:31 cue in the 14:15 tick, neither earlier. Redo the midnight and DST tests the same way. The prewarm window `[tick + 30, tick + 45)` stays.
- R5. Fan out the sends. `cue_tick` only selects due subscriptions and kicks one `SEND_REMINDER` task (`premove.send_reminder`) per subscription, with the subscription id and local day. The task claims, sends and deletes `gone` rows. Add the name, the registration and a test that a redelivered task sends once.
- R6. Only users with a session started in the last 14 days get a reminder or a prewarm. Keep 14 in one named constant and add it to the glossary. Tests: a last start 15 days ago gets neither. A user who just finished a first session gets both.
- R7a. Drop the "prewarms while push is off" sentence in step 23 and the "push off" case. Under Decision 2A there are no subscriptions then. Log the count instead.
- R7b. Test that every name in `known_timezones()` works with `AT TIME ZONE` in Postgres. One unreadable timezone must not fail the whole tick.
- Also: `WebPusher` must not follow redirects. Use a session with `max_redirects = 0`. A 302 returns `failed`, with a test.
- Part 1 note: the host allowlist is `PUSH_HOSTS` in `api/src/premove/push/store.py`. The sender can call `is_push_endpoint` again before each POST.
17. After part 1 merges: `git switch main`, `git pull`, `git switch -c feat/web-push-cues`.
18. `uv add --package premove-api pywebpush` (adds to `api/pyproject.toml`). Run `uv tree --package premove-api` and list the new transitive packages and licenses in the PR.
19. Tests first: `api/tests/test_push_sender.py`, `api/tests/test_push_cues.py`, then `workers/tests/test_tasks.py` additions.
20. `api/src/premove/push/sender.py`:
    - `Pusher` protocol: `send(subscription, payload) -> SendResult` (`sent`, `gone`, `failed`).
    - `WebPusher` wraps `pywebpush.webpush` with `vapid_private_key`, `vapid_claims={"sub": vapid_subject}`, `ttl=3600`, a 10 s timeout, inside `asyncio.to_thread`. It takes an optional `requests_session`, so tests pass a fake push service.
    - 404 or 410 from the push service means `gone`. Other errors log and mean `failed`.
21. `api/src/premove/push/cues.py`. One tick is the 15-minute window that starts at `floor(now, 15 min)`.
    - `due_reminders(conn, tick)`: subscriptions whose user's `cue_time` falls in `[tick, tick + 15 min)` in `users.timezone`. Postgres converts with `AT TIME ZONE`. Minute math modulo a day handles midnight. It skips users whose session of that local day is `completed`, and rows already sent that day (`last_cue_on`).
    - `claim(conn, subscription_id, local_day)`: `UPDATE ... SET last_cue_on = :day WHERE last_cue_on IS DISTINCT FROM :day RETURNING id`. A redelivered task cannot send twice.
    - `due_prewarms(conn, tick)`: user ids whose cue falls in `[tick + 30 min, tick + 45 min)`. Users with no `training_settings` row have no cue, so they never appear.
    - `send_reminders(engine, pusher, tick)`: claim, then send `{title: "Premove", body: "Today's session is ready", url: "/session"}`. `gone` deletes the row. Returns counts.
    - `prewarm(engine, cache, user_id, at)`: one transaction, `today_session(conn, user_id, at)`, then `cache.put` unless `empty`. `SetupMissing` logs and returns. `at` is the cue instant, so a cue just after midnight builds the right local day.
22. Task names in `api/src/premove/jobs/names.py`: `CUE_TICK = "premove.cue_tick"`, `PREWARM_SESSION = "premove.prewarm_session"`.
23. `workers/src/premove_workers/tasks.py`:
    - `CUE_TICK_CRON = "*/15 * * * *"`. `cue_tick(context)` reads `due_prewarms` and kicks one `PREWARM_SESSION` per user through `context.broker`, then runs `send_reminders`. While `push_enabled` is false it still prewarms and logs "push off".
    - `prewarm_session(user_id: str, at: str)`: calls `prewarm`.
    - The engine, the cache and the pusher live in one `WorkerResources` object, built lazily on first use and closed on `TaskiqEvents.WORKER_SHUTDOWN`. The nightly sync keeps its own engine.
    - `register` adds both tasks. Only `cue_tick` has a cron label.
24. `api/src/premove/push/keys.py`: `python -m premove.push.keys` prints a new VAPID key pair as `.env` lines, using `py_vapid` (a pywebpush dependency). Shrish runs it once before production.
25. Docs. Checks. Push `feat/web-push-cues`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
Part 1:
- Create: `api/src/premove/push/__init__.py`, `api/src/premove/push/router.py`, `api/src/premove/push/store.py`, `api/migrations/versions/<rev>_push_subscriptions.py`, `api/tests/test_schema_push.py`, `api/tests/test_push_routes.py`, `web/public/sw.js`, `web/app/manifest.ts`, `web/app/icon.svg`, `web/lib/push/push.ts`, `web/lib/push/push.test.ts`, `web/app/session/push-prompt.tsx`, `web/app/session/push-prompt.test.tsx`.
- Change: `api/src/premove/db/models.py`, `api/src/premove/settings.py`, `api/src/premove/main.py`, `.env.example`, `web/next.config.ts`, `web/app/session/session-run.tsx`, `packages/api-client/openapi.json`, `packages/api-client/src/schema.d.ts`, `api/tests/test_migrations.py` if it lists heads.

Part 2:
- Create: `api/src/premove/push/sender.py`, `api/src/premove/push/cues.py`, `api/src/premove/push/keys.py`, `api/tests/test_push_sender.py`, `api/tests/test_push_cues.py`.
- Change: `api/pyproject.toml`, `uv.lock`, `api/src/premove/jobs/names.py`, `workers/src/premove_workers/tasks.py`, `workers/tests/test_tasks.py`.

## Tests (written first for chess logic)
No chess logic here. Tests still come first.

Part 1, API (`pytest -q --tb=short -p no:cacheprovider --basetemp <job tmp>`):
- `test_schema_push.py`: endpoint unique, `http://` endpoint fails the check, user delete cascades.
- `test_push_routes.py`:
  - `GET /push/key` 401 signed out, 404 while keys are placeholders, 200 with the key under test settings.
  - `PUT /push/subscription` 401 signed out, 204 saves one row, a repeat updates keys and keeps one row.
  - The same endpoint from another user moves to that user.
  - 422 for an `http://` endpoint, an extra field, an overlong key. 413 over 4 KB.

Part 1, web (`npx vitest run lib/push app/session`):
- `push.test.ts`: unsupported without `PushManager`. `enablePush` with permission denied returns `denied` and sends no PUT. Key 404 returns `off`. Success PUTs the subscription JSON. A PUT 5xx returns `error`.
- `push-prompt.test.tsx`: button shows for signed-in with `default`. Hidden for guests, unsupported and denied. A tap calls `enablePush`. Granted calls `refreshPush` once.

Part 2, API:
- `test_push_sender.py`: a fake `requests_session` stands for the push service. A 201 means `sent`, and the request carries VAPID `Authorization`, `Content-Encoding: aes128gcm` and `TTL`. A 410 or 404 means `gone`. A 500 or a timeout means `failed`. Test subscription keys come from `cryptography` P-256 at test time.
- `test_push_cues.py` (database):
  - A user in Asia/Kolkata with cue 19:30 is due in the tick 14:00 UTC. Not due at 13:45 or 14:15.
  - A cue 00:05 is due in the tick that starts at 00:00 local. A cue 23:55 is due in the 23:45 tick (midnight math).
  - A DST zone (Europe/Berlin) on the change day picks the right UTC tick.
  - A user with a completed session for that local day gets no reminder.
  - `claim` twice on one day returns the id once.
  - `send_reminders` with a fake pusher: `gone` deletes the row, `failed` keeps it.
  - `due_prewarms` lists a user whose cue is 30 to 45 minutes ahead. A user without `training_settings` never appears.
  - `prewarm` saves one session row and puts the entry in a memory cache. A cue at 00:10 prewarmed at 23:40 builds the next local day. An empty plan saves nothing and caches nothing.

Part 2, worker (`pytest -q --tb=short -p no:cacheprovider` in `workers/`):
- `register` adds `PING`, `NIGHTLY_SYNC`, `CUE_TICK`, `PREWARM_SESSION`.
- The schedules are the nightly sync and `cue_tick` at `*/15 * * * *`. `prewarm_session` has no cron.
- On an `InMemoryBroker`, `cue_tick` with fake cue functions kicks one `PREWARM_SESSION` per due user and sends through a fake pusher. No due users means no kicks.

## Done means (each check has a command and its expected result)
Part 1:
- `uv run pytest api/tests/test_schema_push.py api/tests/test_push_routes.py api/tests/test_migrations.py -q` passes.
- `uv run ruff check api` and `uv run mypy api/src api/tests` report no errors.
- `npx vitest run lib/push app/session` in `web/` passes.
- `npm run typecheck`, `npm run lint`, `npm run format:check` in `web/` are clean.
- `git diff --exit-code packages/api-client` is clean after regenerating.
- Manual, desktop Chrome on `http://127.0.0.1:3000` (localhost is a secure context): `/sw.js` loads with `no-cache`. `/manifest.webmanifest` loads. With placeholder keys the end screen shows no prompt.
- CI green on the PR.

Part 2:
- `uv run pytest api/tests/test_push_sender.py api/tests/test_push_cues.py -q` passes.
- `uv run pytest workers/tests -q -p no:cacheprovider` passes.
- `uv run ruff check api workers` and `uv run mypy api/src api/tests workers/src workers/tests` report no errors.
- `python -m premove.push.keys` prints two lines that start `VAPID_PUBLIC_KEY=` and `VAPID_PRIVATE_KEY=`.
- CI green on the PR.
- Manual phone checks (Android Chrome, installed iOS PWA): see Decisions 4.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `docs/product/phase-d-decisions.md`: D6 "Part 1" and "Part 2" blocks under Web push. Record the window rule, the claim and the prewarm lead.
- `docs/reference/schema-v1.md`: `push_subscriptions`.
- `docs/reference/environment.md`: the three `VAPID_*` variables.
- `docs/reference/versions.md`: pywebpush (part 2).
- `ARCHITECTURE.md`: a `push` row in API modules, `web/lib/push/` in the code map, worker row names the cue job.
- `docs/reference/glossary.md`: "cue tick", "prewarm".
- Docstrings on every new function. Route docstrings feed `openapi.json`.

## Decisions for Shrish (plain language: options, recommendation, why)
1. How the browser gets the VAPID public key.
   - A: `GET /push/key` from the API. B: a `NEXT_PUBLIC_VAPID_PUBLIC_KEY` baked in at `next build`.
   - Recommend A. One variable in `.env`. The API also says when push is off, so the prompt hides itself.
2. Who gets a prewarm build.
   - A: users with a cue and at least one push subscription. B: every user with a cue.
   - Recommend A. Only reminded users open at a known time. B builds sessions nobody may open. Both build nothing for users without a cue.
3. Reminder after today's session is done.
   - Recommend: skip it. A reminder for finished work trains users to ignore the push.
4. Placeholder keys and the phone checks.
   - With `changeme` keys, push is off: no prompt, no sends. The cue job still prewarms.
   - A phone needs https for a service worker. The dev server on the LAN is plain http.
   - Recommend: test sending locally on desktop Chrome after you put keys from `python -m premove.push.keys` into `.env` once. Defer the Android and installed iOS checks to the first https deploy. HANDOFF tracks them as open.
   - Option: a Cloudflare quick tunnel now. That adds a tool (cloudflared), so it needs its own approval.
5. App icon.
   - Recommend one SVG icon now (`web/app/icon.svg`). iOS shows a page snapshot on the home screen without a PNG. Real icons come with branding work.

## Risks and things out of scope
- Out of scope: email, unsubscribe UI, settings toggle for reminders, the Monday recap push (D7), server game import before a reminder, offline caching in the service worker.
- A missed scheduler tick skips that window's reminders. Acceptable for a habit cue. The claim stops double sends on redelivery.
- The cue query scans `training_settings` each tick. Fine at current scale. A later index on cue minute in UTC can replace it. Logged in the issues log.
- pywebpush is synchronous (requests). Sends run in a thread with a 10 s timeout. At scale, batching or an async sender replaces it.
- pywebpush pulls aiohttp and requests into the API image. Image size grows by a few MB.
- iOS Safari outside the home screen has no `PushManager`. The prompt hides there.
- A changed cue time takes effect on the next tick. No migration of past `last_cue_on`.
- Dev machine: tests need Docker Postgres and Valkey. Quit the Claude desktop app first. Stop containers after.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `pywebpush` 2.5.x (part 2), MPL-2.0. Encrypts the payload (RFC 8291) and signs the VAPID JWT (RFC 8292). Writing that crypto by hand is error-prone. It is the reference Python library of the web-push-libs project.
  - Transitive: `py-vapid` (MPL-2.0), `http-ece` (MIT), `aiohttp` (Apache-2.0), `requests` (Apache-2.0). `cryptography` (Apache-2.0 or BSD) moves to 47 or newer. The PR lists the exact `uv tree` diff.
  - MPL-2.0 is file-level copyleft. We use it unmodified as a library, so our code keeps its own license.
- No new service. No new top-level folder. `api/src/premove/push/` is a new API module and `web/lib/push/` a new web folder.
- Web: none. `manifest.ts`, the service worker and the Push API are built into Next.js and browsers.

## Review (Cowork, 2026-11-29)

Verdict: approve with 7 required changes. Items 1, 2 and 3 are fixes in part 1. Items 4 to 7 are fixes in part 2. Checklist items 1, 2, 3, 4, 6, 7, 9, 10 and 11 pass. Item 5 (security) fails until change 1 lands. Item 8 (size) passes as two sequential PRs of about 600 lines each. The plan matches coach-and-scale-design.md 5.2.

### Required changes

Part 1

1. Allow only known push hosts. `PUT /push/subscription` stores any https URL, and the worker later POSTs to it. A user could aim the worker at an internal service on the VM (blind SSRF).
   - Accept an endpoint only when its host is one of the browser push services: `fcm.googleapis.com`, `updates.push.services.mozilla.com`, `web.push.apple.com`, and `*.notify.windows.com`. Keep the list in one constant. Check it against each vendor's docs.
   - Any other host returns 422. Tests: an internal host, an IP address and a look-alike host such as `fcm.googleapis.com.evil.example` all fail.
2. Cap subscriptions at 5 per user. A sixth distinct endpoint returns 409 "Too many devices". A known endpoint still upserts. Test both.
3. `sw.js` opens a notification `url` only when it starts with `/` and not `//`. Otherwise it opens `/session`. Test the rule in `push.test.ts` by exporting the check as a pure function, or note why it cannot be tested.

Part 2 (record these in the plan now so the part 2 session reads them)

4. Send a reminder at the first tick at or after the cue, never before it. The window is `(tick - 15 min, tick]`, not `[tick, tick + 15 min)`. As written, a 19:20 cue gets its push at 19:15. Update the tests: a 19:30 IST cue is due in the 14:00 UTC tick, a 19:31 cue in the 14:15 tick, and neither before. Redo the midnight and DST cases the same way. The prewarm window `[tick + 30, tick + 45)` stays, so the build finishes before the send.
5. Fan out the sends. `cue_tick` only selects due subscriptions and kicks one `SEND_REMINDER` task per subscription (`premove.send_reminder`, arguments: subscription id and local day). The task claims, sends and deletes `gone` rows. Sending inline grows with users and can pass the 15-minute tick. Prewarm already fans out the same way. Add the task name, the registration and the tests (a redelivered task sends once).
6. Stop reminders and prewarm for lapsed users. Only users with a session started in the last 14 days get either. Use a named constant. Add it to the glossary.
   - Reason: `_recent_entries` counts every saved session as used for 180 days, so prewarming a user who never opens burns puzzles they will never see. Daily pushes to a lapsed user also teach people to turn push off. Win-back belongs to D7.
   - Tests: a user whose last started session is 15 days old gets no reminder and no prewarm. A user who just finished their first session does.
7. Fix two inconsistencies.
   - Step 23 says the cue job prewarms while push is off. Under Decision 2A there are no subscriptions while push is off, so nothing is built. Remove that sentence and the "push off" case, and log the count instead.
   - Add a test that every name in `known_timezones()` works with `AT TIME ZONE` in Postgres, and that one unreadable timezone does not fail the whole tick.

Also in part 2: `WebPusher` must not follow redirects. Use a session with `max_redirects = 0` and add a test where a 302 returns `failed`.

### Decisions for Shrish

1. VAPID key from `GET /push/key`: agree with A.
2. Prewarm for subscribed users only: agree with A. It matches 5.2 ("users who will be reminded"). Users without push still get the on-open build.
3. No reminder after today's session is done: agree.
4. Phone checks: agree. Desktop Chrome now, Android and iOS at the first https deploy, tracked as open in HANDOFF.md. D6 is not fully verified until then. No tunnel tool.
5. One SVG icon: agree.
6. New: the 14-day lapse rule in change 6. Recommend 14 days, as one constant that is easy to change.

### Notes (no change needed)

- A send that fails after the claim is not retried that day. For a habit cue this is acceptable. Count it in the log.
- pywebpush is MPL-2.0, used unmodified. The plan lists aiohttp and a `cryptography` bump as transitive. Check both in `uv tree` before you rely on them. If the `cryptography` bump conflicts with another pin, stop and report.
- Tests need Docker Postgres and Valkey. Quit the Claude desktop app first.
