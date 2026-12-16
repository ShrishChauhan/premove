# D14 Reminders that fade

Design queue row D14 (`plans/design-queue.md`, evidence section #motivation in the "Premove design loop" artifact). Branch `feat/fading-reminders`.

## Goal

After 5 days of sessions started within an hour before the cue, ask the user to stop the reminder. The habit holds without it, and the copy says so. Turning the reminder back on is one tap. The same control turns the reminder off at any time, which D7 found missing. A control turn-off joins the D7 weekly opt-out query. A metric query checks that sessions near the cue stay level after a stop.

## How the reminder works now (D6, D7)

- `cue_tick` runs every 15 minutes. `due_reminders` lists subscriptions whose cue lies in the last 30 minutes. `send_reminder` claims the day, draws send or hold and logs `cue_reminders`.
- The reminder goes out at the first tick at or after the cue instant. A session that starts before the cue instant always starts before the reminder.
- A session starts at its first attempt: `min(created_at - time_ms)` over its attempts (D7 metric).
- The only opt-out signal is a `gone` push answer that leaves no subscription. The web app has no turn-off control.
- The end screen `PushPrompt` offers "Remind me at my cue time" and then shows "Reminders are on".

## Design

### The 5-day rule (pure, `api/src/premove/push/fade.py`)

- `FADE_DAYS = 5`. `EARLY = 1 h`.
- `cue_instant(day, cue, zone)`: the local date plus the cue time in the user's zone, as a UTC instant. Same rule as `_CUES` in `cues.py`.
- `early_day(day, starts, cue, zone)`: some session start lies in `[cue - 1 h, cue)` of that local day. A start before the cue is before the reminder.
- `fade_due(starts, cue, zone, today, since)`: true when each of the 5 local days ending `today` is an early day. Only starts after `since` count. `since` is the user's latest choice (below), so a "Keep it" or a turn-back-on needs 5 fresh days before the next ask.
- The ask shows on the end screen, after today's session started, so the 5 days end today.

### The choice log (migration `reminder_choices`)

One row per tap. Columns: `id`, `user_id` (cascade), `choice` (`off`, `on`, `keep`), `source` (`fade` for the ask, `control` for the on and off control), `chosen_at`. Checks: known choice, known source, `fade` gives `off` or `keep`, `control` gives `off` or `on`. Index `(user_id, chosen_at)`.

- The reminder is on unless the latest `off` or `on` row is `off`. No row means on.
- A log and not a column on `training_settings`: the metric needs each stop time, and the opt-out query needs each control turn-off.

### Sending

`due_reminders` skips a user whose reminder is off. The subscription stays, so turning back on needs no browser permission prompt. Prewarm stays as it is: a user who stopped the reminder still opens near the cue.

### Routes (push module)

- `GET /push/reminder`: `{on, ask_to_stop}`. `ask_to_stop` is true when the reminder is on, the user has a subscription and setup, and `fade_due` holds.
- `PUT /push/reminder` with `{choice, source}`: logs the tap and answers the new state. 422 for `keep` from `control` or `on` from `fade`. A tap that does not change the state logs nothing, except `keep`.
- Both use `CurrentUser` and filter by the caller.

### Web (end screen)

`web/lib/push/reminder.ts`: `getReminder`, `setReminder`. `PushPrompt` reads the state once push is on in this browser.

- Ask (`ask_to_stop`): "Five days in a row, you started before your reminder." "Your habit is holding on its own. Want to stop the reminder? You can turn it back on here any time." Buttons "Stop the reminder" and "Keep it".
- On: "Reminders are on" and a "Turn off" button.
- Off: "Reminders are off" and a "Turn back on" button. After a stop from the ask: "Reminder stopped. Your habit is holding on its own."
- Motion: none. Static text and buttons, so reduced motion needs nothing.

### Metric queries (growth doc)

- D7 weekly opt-outs: a user opts out in a week with a `gone` (`opted_out_at`) or a `control` turn-off. A `fade` stop is not an opt-out: it is the habit holding.
- D14 level check: per `fade` stop, the share of local days with a session started in `[cue - 1 h, cue + 2 h)`, 14 days before against 14 days after. Done means the after rate stays near the before rate.

## Tests first

- `api/tests/test_reminder_fade.py` (pure): 5 early days ask, 4 do not, a gap day breaks the run, a start at the cue or after does not count, a start 61 minutes early does not count, the window across local midnight, a daylight saving change (America/New_York), only starts after `since` count.
- `api/tests/test_reminder_choice_routes.py` (DB): sign-in needed, on by default, off then on, a repeated off logs once, 422 combinations, `ask_to_stop` after 5 early days with a subscription, false without a subscription, false after `keep` until 5 new days.
- `api/tests/test_push_cues.py`: a user with the reminder off is not due.
- `api/tests/test_schema_reminder_choices.py` (DB): one test per check, the cascade.
- `api/tests/test_authz.py`, `api/tests/test_no_lichess.py`, `api/tests/test_migrations.py`: the new routes and table.
- `web/app/session/push-prompt.test.tsx`: the ask, stop, keep, turn off and turn back on, a failed save, no deficit words in the copy.
- `web/lib/push/reminder.test.ts`: status mapping.

## Security

Both routes need a signed-in user and touch only the caller's rows. `reminder_choices` joins `USER_TABLES`, so deletion and export cover it. No notification goes to a real device in tests.

## Dependencies

None.

## Size

About 60 pure rule, 30 model, 50 migration, 90 store and routes, 10 cues, 40 web lib, 70 component. About 350 code lines. Tests, docs and the generated client extra. One PR.

Built: about 340 added code lines without blanks and comments, 530 with them. Tests, docs and the generated client extra. One PR.

## Checks

- `uv run ruff format --check api workers`, `uv run ruff check api workers`, `uv run mypy` on the CI paths pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_reminder_fade.py api/tests/test_cue_reminder.py` passes. DB tests and the migration round trip run in CI.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json` and `npm run generate -w @premove/api-client` give the committed files.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the changed tests pass.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the D14 query and the D7 opt-out change.
- `docs/reference/schema-v1.md`: `reminder_choices`.
- `docs/reference/data-deletion.md`: the new user table.
- `ARCHITECTURE.md`: the push rows.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D14 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D14 and the turn-off control the task names. No settings page.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. Fixed copy, no LLM.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. Two routes, both `CurrentUser`, both owner-filtered. The table is in the deletion rules.
6. Tests: pass. The pure 5-day rule tests come first, timezone and daylight saving included.
7. Done means: pass. The metric query reads `reminder_choices` stop times against session starts.
8. Size: pass. About 350 code lines.
9. No speculative code: pass. One rule, one log, two routes.
10. Plain language: pass. Decisions listed below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. "Before the reminder". Options: (a) a start in the hour before the cue instant, recommended, always before any send and the same on hold days. (b) Before the actual send time, which hold days lack. Built: (a).
2. Five days. Options: (a) 5 local days in a row ending today, recommended, the plain reading of the row. (b) 5 of the last 7. Built: (a).
3. Does a stop from the ask count as an opt-out in D7? Options: (a) no, recommended, it is the habit holding. Only control turn-offs and `gone` count. (b) Count every turn-off. Built: (a).
4. Where the control lives. Built: the session end screen, where reminders turn on. A settings page entry is a later row.

## Status

Built 2026-12-16 on `feat/fading-reminders`. Local checks pass: ruff format and check, mypy, the pure 5-day rule and D7 copy tests, web typecheck, lint, format and vitest on the changed files. The API client is regenerated. DB tests (schema, routes, cues, authz, no-Lichess, privacy, migrations) run in CI. Docker stayed off. No screenshots: no local dev server.
