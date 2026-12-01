# D6 part 2: push sender, cue job and prewarm

- Status: in progress. Last finished step 14. Step 15: DB tests not run. Step 16: PR #98 open, CI blocked by billing
- Session: D6 part 2
- Task: Send the reminder push at the cue time and prewarm today's session before it. Two part 1 follow-ups first.
- Branch: `feat/web-push-cues` from main (#96 is merged, main at f30e9e6)
- Date: 2026-11-29
- Parent plan: `plans/d6-feat-web-push-per-docs-prod-resilient-rabbit-of-c0c0a037-df51-4493-8b03-d73bbc4e78fc.md`. This file replaces its part 2 steps 17 to 25 and part 2 tests. It folds in review changes R4 to R7, the redirect note, and new follow-ups R8 and R9.

## Context
- Part 1 (PR #96) collects subscriptions: `GET /push/key`, `PUT /push/subscription`, `push_subscriptions` with `last_cue_on`, `sw.js`, `web/lib/push/push.ts`, `PushPrompt`.
- Nothing sends a push yet. Nothing prewarms. `jobs/names.py` has only `PING` and `NIGHTLY_SYNC`.
- Two part 1 gaps found after review:
  - R8. `enablePush` fetches the key before `Notification.requestPermission()`. Safari drops the user gesture across that await, so the ask can fail. Ask first.
  - R9. `subscribeAndSave` reuses any stored subscription. After a VAPID key change, every push to it fails. Compare the key and resubscribe.

## Summary of where we stand
- #96 merged. Main is clean. No failing tests.
- Open: manual desktop Chrome check of part 1, phone checks at the first https deploy.
- Next: this plan, after Cowork review.

## Goal
- At the first 15-minute tick at or after the cue, one push goes to each subscription of an active user (R4, R6).
- About 30 to 45 minutes before the cue, the worker builds and caches today's session for that user.
- Each send runs as its own task and sends at most once per local day (R5).
- The browser asks for permission inside the tap (R8) and drops a subscription made with an old key (R9).

## Steps (in order, with file paths)

### A. Branch and dependency
1. `git switch main`, `git pull`, `git switch -c feat/web-push-sender` (part 2a). Part 2b branches `feat/web-push-cues` from main after 2a merges.
2. `uv add --package premove-api "pywebpush>=2.5,<3"`. Then `uv tree --package premove-api --invert --package pywebpush` and paste the result in the PR. Expected from a dry resolve today (see New dependencies): only `pywebpush`, `py-vapid` and `http-ece` are new to `uv.lock`. The rest are already locked for other workspace packages. Stop and report if `uv add` moves any locked version.

### B. Part 1 follow-ups (R8, R9), tests first
3. `web/lib/push/push.test.ts`, new cases (see Tests). Run them and see them fail.
4. R8 in `web/lib/push/push.ts` `enablePush`:
   - First await is `Notification.requestPermission()`. Not granted returns `denied` or `dismissed`, with no network call.
   - Then `fetchKey`. `off` or `error` returns as before.
   - Update the docstring: the button shows only after `pushAvailable()` is true, so a server with push off still never shows the prompt.
5. R9 in `subscribeAndSave`:
   - New pure helper `sameKey(stored: ArrayBuffer | null, key: Uint8Array): boolean`, exported for tests. Byte-wise compare.
   - Read `getSubscription()`. When it exists and `options.applicationServerKey` differs from `keyBytes(key)`, call `unsubscribe()`, then `subscribe` with the new key.
   - A `null` stored key keeps the subscription. Some browsers leave it out. Resubscribing on every end screen would churn endpoints into the 5-device cap.
   - The old endpoint row stays on the server. Its next send returns 404 or 410, and the task deletes it (step 9).

### C. Sender
6. Tests first: `api/tests/test_push_sender.py` (cases under Tests).
7. `api/src/premove/push/sender.py`:
   - `SendResult = Literal["sent", "gone", "failed"]`. `Pusher` protocol: `async send(subscription, payload) -> SendResult`.
   - `WebPusher(settings, session: requests.Session | None = None)`. Builds its own session with `max_redirects = 0` when none is passed. Redirect note from review.
   - `send` calls `is_push_endpoint` from `push/store.py` first. A failing host returns `failed` with no request.
   - Then `pywebpush.webpush(..., vapid_private_key, vapid_claims={"sub": vapid_subject}, ttl=3600, timeout=10, requests_session=session)` inside `asyncio.to_thread`.
   - 2xx is `sent`. 404 or 410 is `gone`. Any 3xx, other status, `TooManyRedirects`, timeout or `WebPushException` logs and is `failed`.
8. `api/src/premove/push/keys.py`: `python -m premove.push.keys` prints `VAPID_PUBLIC_KEY=` and `VAPID_PRIVATE_KEY=` lines from `py_vapid`, base64url. Shrish runs it once before production.

### D. Cue queries and actions
9. Tests first: `api/tests/test_push_cues.py` (database cases under Tests).
10. `api/src/premove/push/cues.py`. A tick is `floor(now, 15 min)` in UTC.
    - `ACTIVE_DAYS = 14`. A user is active when a session with status `started` or `completed` has `scheduled_for >= local today - ACTIVE_DAYS`. Prewarmed rows stay `scheduled`, so a prewarm never keeps a user active by itself (R6).
    - Readable zones only (R7b): every query joins `users.timezone` to `pg_timezone_names`. A user with an unreadable zone is skipped, not an error. `unreadable_zones(conn)` counts them for the log.
    - `due_reminders(conn, tick) -> list[Due]` where `Due = (subscription_id, local_day)`. The local cue minute lies in `(tick - 15 min, tick]` in the user's zone (R4). Minute math modulo 1,440 handles midnight. `local_day` is the local date at the cue instant. Excludes users not active, users whose session for `local_day` is `completed` (Decision 3), and rows with `last_cue_on = local_day`.
    - `due_prewarms(conn, tick) -> list[Prewarm]` where `Prewarm = (user_id, cue_at)`. Cue in `[tick + 30, tick + 45)`. Active users with at least one subscription (Decision 2A). Users without `training_settings` have no cue and never appear.
    - `claim(conn, subscription_id, local_day) -> bool`: `UPDATE ... SET last_cue_on = :day WHERE id = :id AND last_cue_on IS DISTINCT FROM :day RETURNING id`.
    - `send_reminder(engine, pusher, subscription_id, local_day) -> SendResult | None`: claim in its own transaction, then send `{title: "Premove", body: "Today's session is ready", url: "/session"}` outside it. `gone` deletes the row. `None` means already claimed or the row is gone.
    - `prewarm(engine, cache, user_id, cue_at)`: one transaction, `today_session(conn, user_id, cue_at)`, then `cache.put` unless status `empty`. `SetupMissing` logs and returns. `cue_at` picks the right local day for a cue just after midnight.

### E. Worker
11. Task names in `api/src/premove/jobs/names.py`: `CUE_TICK = "premove.cue_tick"`, `PREWARM_SESSION = "premove.prewarm_session"`, `SEND_REMINDER = "premove.send_reminder"` (R5).
12. Tests first: additions to `workers/tests/test_tasks.py` (cases under Tests).
13. `workers/src/premove_workers/tasks.py`:
    - `CUE_TICK_CRON = "*/15 * * * *"`.
    - `cue_tick(context)`: one read transaction for `due_prewarms` and `due_reminders`. Kicks one `PREWARM_SESSION(user_id, cue_at)` per prewarm and one `SEND_REMINDER(subscription_id, local_day)` per reminder through `context.broker`. Logs the counts, `push_enabled` and `unreadable_zones`. No "push off" branch (R7a).
    - `prewarm_session(user_id: str, cue_at: str)` calls `prewarm`. `send_reminder(subscription_id: str, local_day: str)` calls `cues.send_reminder`.
    - `WorkerResources`: engine, cache and pusher, built lazily on first use. Closed on `TaskiqEvents.WORKER_SHUTDOWN`. `nightly_sync` keeps its own engine.
    - `register` adds all five tasks. Only `nightly_sync` and `cue_tick` carry a cron label.

### F. Docs and finish
14. Docs (list under Docs). Update the parent plan's Status line to point here.
15. Run every check under "Done means".
16. Push `feat/web-push-cues`, open the PR with the `uv tree` output and licenses, confirm CI is green, run /handoff.

## Files to create or change
- Create: `api/src/premove/push/sender.py`, `api/src/premove/push/cues.py`, `api/src/premove/push/keys.py`, `api/tests/test_push_sender.py`, `api/tests/test_push_cues.py`.
- Change: `api/pyproject.toml`, `uv.lock`, `api/src/premove/jobs/names.py`, `workers/src/premove_workers/tasks.py`, `workers/tests/test_tasks.py`, `web/lib/push/push.ts`, `web/lib/push/push.test.ts`.
- Docs: listed under Docs.

## Tests (written first for chess logic)
No chess logic. Tests still come first.

Web, R8 and R9 (`npx vitest run lib/push`):
- `enablePush` calls `requestPermission` before any fetch. Assert the call order with one shared log array.
- Denied returns `denied` with zero fetch calls. Dismissed returns `dismissed` with zero fetch calls.
- Granted, then key 404, returns `off`.
- `sameKey`: equal bytes true, one byte off false, different length false.
- A stored subscription with the same key is reused: no `unsubscribe`, no `subscribe`.
- A stored subscription with another key: `unsubscribe` once, `subscribe` once with the new key, PUT the new endpoint.
- A stored subscription with a `null` key is reused.

API sender (`uv run pytest api/tests/test_push_sender.py -q --tb=short -p no:cacheprovider --basetemp <job tmp>`):
- A fake `requests.Session` stands for the push service. Subscription keys come from `cryptography` P-256 at test time.
- 201 is `sent`. The request carries VAPID `Authorization`, `Content-Encoding: aes128gcm` and `TTL: 3600`.
- 404 and 410 are `gone`. 500 and a timeout are `failed`.
- A 302 is `failed`, and the fake sees exactly one request (no redirect followed).
- The default session has `max_redirects == 0`.
- An endpoint outside `PUSH_HOSTS` is `failed` with no request.

API cues (database, `test_push_cues.py`):
- R4 window. Asia/Kolkata, cue 19:30: due in the 14:00 UTC tick. Not in 13:45, not in 14:15.
- R4 window. Cue 19:31: due in the 14:15 tick. Not in 14:00.
- R4 midnight. Asia/Kolkata, UTC tick 18:30 on day D (local 00:00 on D+1). Cue 00:00 is due with `local_day` D+1. Cue 23:59 (18:29 UTC) is due in the same tick with `local_day` D. The day comes from the cue instant, not the tick.
- R4 DST. Europe/Berlin on 2026-03-29, cue 09:00 (CEST, UTC+2): due in the 07:00 UTC tick, not 08:00. On 2026-10-25, cue 09:00 (CET, UTC+1): due in the 08:00 UTC tick.
- Decision 3. A `completed` session for `local_day` means no reminder.
- `claim` twice on one day returns true once. A new local day claims again.
- R5. `send_reminder` twice for the same subscription and day calls the fake pusher once (redelivery).
- `send_reminder`: `gone` deletes the row, `failed` keeps it with `last_cue_on` set.
- Prewarm window. A cue 30 minutes after the tick is listed. 45 minutes is not. A user without `training_settings` never appears. A user with no subscription never appears.
- R6. Last `started` session 15 local days ago: no reminder, no prewarm. 14 days ago: both.
- R6. A user who just finished a first session: due for both on the next day's ticks.
- R6. A user with only a `scheduled` (prewarmed) row 3 days ago and nothing else: neither.
- R7b. Every name in `known_timezones()` works in `SELECT now() AT TIME ZONE tz FROM unnest(:names)`. The failure message lists the missing names.
- R7b. One user with timezone `Mars/Olympus` (set by SQL, no check on the column) and one valid user: `due_reminders` returns the valid one. `unreadable_zones` returns 1.
- `prewarm` saves one session row and puts the entry in a memory cache. A cue at 00:10 prewarmed at 23:40 builds the next local day. An empty plan saves nothing and caches nothing. `SetupMissing` raises nothing.

Worker (`uv run pytest workers/tests -q -p no:cacheprovider`):
- `register` adds `PING`, `NIGHTLY_SYNC`, `CUE_TICK`, `PREWARM_SESSION`, `SEND_REMINDER`.
- Schedules are the nightly sync and `cue_tick` at `*/15 * * * *`. The other two have no cron.
- On an `InMemoryBroker`, `cue_tick` with fake cue functions kicks one `PREWARM_SESSION` per due user and one `SEND_REMINDER` per due subscription. No due rows means no kicks.
- R7a. No "push off" case. The tick logs its counts.

## Done means (each check has a command and its expected result)
- `uv run pytest api/tests/test_push_sender.py api/tests/test_push_cues.py -q -p no:cacheprovider --basetemp <job tmp>` passes.
- `uv run pytest api/tests -q -p no:cacheprovider --basetemp <job tmp>` passes (Docker Postgres and Valkey, 3 GB cap).
- `uv run pytest workers/tests -q -p no:cacheprovider` passes.
- `uv run ruff check api workers`, `uv run ruff format --check api workers` and `uv run mypy api/src api/tests workers/src workers/tests` report no errors.
- `npx vitest run lib/push app/session` in `web/` passes. `npm run typecheck`, `npm run lint`, `npm run format:check` are clean.
- `uv run python -m premove.push.keys` prints two lines that start `VAPID_PUBLIC_KEY=` and `VAPID_PRIVATE_KEY=`.
- `git diff --exit-code packages/api-client` is clean. No route changes in this part.
- CI green on the PR.
- Manual, desktop Chrome, after real keys go into `.env` once: an end screen tap shows the browser ask at once. A worker tick at the cue time shows one notification. Shrish runs the dev server and worker in his terminal.
- Android and installed iOS checks stay open until the first https deploy.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- `docs/product/phase-d-decisions.md`: D6 "Part 2" block. The window rule `(tick - 15, tick]`, the prewarm lead, the fan-out, the claim, the 14-day rule, unreadable zones, the R8 and R9 browser rules.
- `docs/reference/versions.md`: pywebpush, py-vapid, http-ece.
- `docs/reference/glossary.md`: "cue tick", "prewarm", "active user (14 days)".
- `ARCHITECTURE.md`: `push` row names sender and cues. Worker row names the three new tasks.
- `docs/reference/environment.md`: how to make real `VAPID_*` values with `python -m premove.push.keys`.
- Docstrings on every new function.

## Decisions for Shrish (plain language: options, recommendation, why)
1. PR size. Estimate is about 850 changed lines: about 450 code and 400 tests. The guardrail says split near 400.
   - A: one PR on `feat/web-push-cues`, as the reviewed plan said.
   - B: two sequential PRs. 2a `feat/web-push-sender` (sections A to C: R8, R9, dependency, sender, keys, about 350 lines). 2b `feat/web-push-cues` from main after 2a merges (sections D to F, about 500 lines).
   - Recommend B. Each PR stays reviewable, and 2a ships the browser fixes sooner.
2. What counts as "a session started" for the 14-day rule.
   - Recommend status `started` or `completed`. A `scheduled` row is created by any open or prewarm, so counting it would keep users active forever.
3. A `null` stored `applicationServerKey` (R9).
   - Recommend keep the subscription. Resubscribing would churn endpoints into the 5-device cap.

## Risks and things out of scope
- Out of scope: email, unsubscribe UI, a reminder toggle in settings, the Monday recap (D7), win-back pushes for lapsed users (D7), offline caching.
- R8 moves the ask before the key fetch. A server that turns push off between `pushAvailable` and the tap shows the ask and then returns `off`. Rare and harmless.
- `pg_timezone_names` costs a function scan per query. Fine at current scale.
- A failed send after the claim is not retried that day. The tick logs the count.
- pywebpush is synchronous (requests). Each send runs in a thread with a 10 s timeout.
- The cue query scans `training_settings` each tick. Already in the issues log.
- Dev machine: tests need Docker Postgres and Valkey. Quit the Claude desktop app first. Stop containers after.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `pywebpush` 2.5.0, MPL-2.0. Encrypts the payload (RFC 8291) and signs the VAPID JWT (RFC 8292). Hand-written crypto is error-prone. Used unmodified as a library.
- Resolved on 2026-11-29 with `uv pip compile` of the current `premove-api` export plus `pywebpush`, in the job tmp dir:
  - New to `uv.lock`: `py-vapid` 1.9.6 (MPL-2.0), `http-ece` 1.2.1 (MIT).
  - New to the API image, already in `uv.lock` for other workspace packages: `cryptography` 50.0.2 (Apache-2.0 OR BSD-3-Clause), `cffi` 2.1.1 (MIT-0), `pycparser` 3.12 (BSD-3-Clause), `requests` 2.34.2 (Apache-2.0), `urllib3` 2.8.0 (MIT), `charset-normalizer` 3.5.2 locked (MIT).
  - Already in the API image: `aiohttp` 3.14.5 (via taskiq), `certifi`, `idna`.
  - No `cryptography` bump. The lock already holds 50.0.2, which meets pywebpush's floor. The review's bump concern does not apply.
  - Step 2 confirms this with the real `uv tree` after `uv add`.
- No new service. No new top-level folder.

## Review (Cowork, 2026-11-29)

Verdict: approve with 3 required changes. Checklist items 1 to 7 and 9 to 11 pass. Item 8 (size) passes with Decision 1 option B. The plan applies R4 to R9, and its dependency check is accurate: nothing in `uv.lock` moves.

### Required changes

1. Widen the reminder window so a missed tick does not lose reminders. A worker restart or a late tick is normal in production. With `floor(now, 15 min)` and a 15-minute window, one lost tick means no reminder for every user whose cue fell in it.
   - Use `(tick - 30 min, tick]`. Each cue is eligible in two consecutive ticks. The claim (`last_cue_on`) makes the second tick skip it, so nothing sends twice. A missed tick sends at most 30 minutes late.
   - The prewarm window `[tick + 30, tick + 45)` stays. A missed tick there costs only a build on open.
   - Tests: a cue in `(tick - 30, tick - 15]` is due, and a cue at or before `tick - 30` is not. After `send_reminder` claims it in tick T, the next tick T + 15 lists no row for it. Update the R4 cases so the not-due checks use the new bound: the 19:30 IST cue is not due in the 13:45 UTC tick, and it is due in the 14:15 tick only when unclaimed.
   - Update the goal line and the glossary entry for "cue tick".
2. Remove the `.env` edit from the build checks. CLAUDE.md says never ask Shrish to edit `.env` mid-build, and a real VAPID pair in a committed file would trip gitleaks. Change the manual line in "Done means": the end-to-end desktop push check is optional. Shrish runs it once after he generates real keys with `python -m premove.push.keys`, and HANDOFF.md lists it as open. The fake push service tests cover the send path for the build.
3. Add a logging rule to the sender. Logs carry the subscription id and the result, never the endpoint URL or the keys. A push endpoint works as a secret. Add a test that captures the log output for a `failed` send and asserts that neither the endpoint nor the `auth` value appears.

### Decisions for Shrish

1. PR size: agree with B. Two sequential PRs, never stacked. 2a is `feat/web-push-sender` (sections A to C: R8, R9, pywebpush, sender, keys). 2b is `feat/web-push-cues` from main after 2a merges (sections D to F). The sender has no caller until 2b. That gap is one short PR long, so it is acceptable.
2. "Started" means status `started` or `completed`: agree.
3. A `null` stored key keeps the subscription: agree.

### Notes (no change needed)

- Spring-forward gap: a cue at a local time that does not exist that day (for example 02:30 in Europe/Berlin on 2026-03-29) never matches, so that user gets no reminder that day. Fall-back overlap matches twice and the claim stops a double send. Add one line to the issues log.
- `python -m premove.push.keys` prints the private key. Run it in a terminal, copy the lines into `.env` once, and keep them out of chat and out of git.
- Sends run in the default thread pool, so a tick of tens of thousands of reminders will take minutes. Fine at stage 0. Revisit at stage 1 with an async sender.
