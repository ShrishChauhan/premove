# D7 Cue reminders with a random hold

Design queue row D7 (`plans/design-queue.md`, evidence section #notify in the "Premove design loop" artifact). Branch `feat/cue-reminders`.

## Goal

At the cue, send the one daily reminder with probability 0.7. Hold it otherwise. Log both arms per user-day. When a fresh game holds a certified moment, the reminder names it as an offer: "Want to look at it?". It never implies a deficit. A metric query in the growth doc gives sessions within 2 hours of the cue, the risk ratio and the weekly opt-out rate. The keep rule is judged later.

## How the reminder works now (D6)

- The scheduler sends `cue_tick` every 15 minutes. It lists due reminders per push subscription (`push.cues.due_reminders`) and kicks one `send_reminder` job each.
- `send_reminder` claims the subscription for the local day (`last_cue_on`), then sends `REMINDER` ("Today's session is ready", `/session`) with `WebPusher`.
- A `gone` answer deletes the subscription. This is the only opt-out signal: the browser dropped the subscription or blocked notifications. The web app has no turn-off button.
- Sessions have no start time. The first attempt's `created_at` marks the start.

## Design

### The draw and the message (pure, `api/src/premove/push/reminder.py`)

- `SEND_SHARE = 0.7`. `cue_arm(user_id, day)`: `send` or `hold`. The first 8 bytes of SHA-256 of `d7/<user id>/<day>` as a fraction of 2^64. Under 0.7 sends. The draw is seeded by the user-day: every device, redelivery and process gets the same arm.
- `FRESH = 48 h`. `reminder_message(receipt, cue_at)`: the receipt's shown moment when its game was played within 48 hours before the cue, else the plain message.
- Copy, all templates, no LLM:
  - plain: "Today's session is ready", url `/session`. Unchanged.
  - held: "Move 23 of a recent game: your knight on f3 was under attack and you kept it safe. Want to look at it?", url `/`.
  - missed (a Not yet receipt): "Move 23 of a recent game has a moment with your knight on e5. Want to look at it?", url `/`. No word of loss or error.
  - The home page shows the receipt card, so `/` opens the moment.

### The log (migration `cue_reminders`)

One row per user and local day the reminder was due. Columns: `id`, `user_id` (cascade), `day`, `arm` (`send` or `hold`), `message` (`plain`, `held` or `missed`), `body` (the text sent, or that would have been), `cue_at`, `logged_at`, `opted_out_at` (nullable). Unique `(user_id, day)`.

- Both arms log the message they drew, so the risk ratio can split by reminder type.
- `body` is stored so a second device sends the same text the same day.
- `cue_at` is the cue instant, so the metric needs no timezone math.

Why a table and not `events`: one row per user-day needs a unique key across parallel device jobs.

### The send (`push/cues.py`)

`send_reminder` keeps its claim. After it:

1. Read the user's row for the day. With none, draw the arm, build the message from `receipt_moves`, insert with `ON CONFLICT DO NOTHING`, then read the row again.
2. Hold: return `held`. Nothing is sent. The claim stays, so the next tick sends nothing.
3. Send: push the stored body and its url.
4. A `gone` answer deletes the subscription as now. When the user has no subscription left, set `opted_out_at` on the day's row.

The worker task returns the new `held` result. No route changes, so the API client stays.

### Metric query

Goes in `docs/product/growth-retention-and-monetization.md`. Per arm and message: user-days, user-days with a session started within 2 hours after the cue (first attempt time), the rate and the risk ratio send over hold. A second query: weekly opt-out rate, users with `opted_out_at` in the week over users with a sent reminder that week.

## Tests first

- `api/tests/test_cue_reminder.py` (pure): the draw is stable, matches a fixed seed value, sends about 70% over 2000 user-days, differs by day for one user. The message: held and missed copy, plain when no receipt or the game is older than 48 hours, the 48-hour edge, no deficit words in any copy.
- `api/tests/test_push_cues.py` (DB): an autouse fixture forces `send` for the existing tests. New tests: a held day sends nothing and logs `hold`, a sent day logs `send`, two devices share one row and one body, a fresh receipt names the moment, a last `gone` sets `opted_out_at`.
- `api/tests/test_schema_cue_reminders.py` (DB): one test per check, the unique day.
- `api/tests/test_migrations.py`: the new table.
- `workers/tests/test_tasks.py`: unchanged API, still passes.

## Security

No new route. The worker writes rows for the user it sends to. `cue_reminders` joins `USER_TABLES`, so deletion and export cover it. Logs carry no endpoint.

## Dependencies

None.

## Size

About 120 lines in `reminder.py` and `cues.py`, 30 model, 60 migration, 10 worker and privacy. About 230 code lines. Tests and docs extra. One PR.

## Checks

- `uv run ruff format --check api workers`, `uv run ruff check api workers`, `uv run mypy` on the CI paths pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_cue_reminder.py` passes. DB tests and the migration round trip run in CI.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the D7 metric queries.
- `docs/reference/schema-v1.md`: `cue_reminders`.
- `docs/reference/data-deletion.md`: the new user table.
- `ARCHITECTURE.md`: the push module row.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D7 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D7. D14 fading stays out.
2. Fixed decisions: pass. Taskiq worker, Postgres, pywebpush. Copy comes from engine-graded receipts through templates. No LLM.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. No new route. The table is in the deletion rules.
6. Tests: pass. Pure tests for the draw and copy come first.
7. Done means: pass. Both arms land in `cue_reminders.arm`. The metric queries read them.
8. Size: pass. About 230 code lines.
9. No speculative code: pass. One arm function, one message function.
10. Plain language: pass. Decisions listed below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Fresh game. Options: (a) played within 48 hours before the cue, recommended, simple and close to the habit loop. (b) Played after the last completed session. Built: (a).
2. Opt-out signal. The app has no turn-off button, so an opt-out is a push service `gone` that leaves the user with no subscription. Hold days never send, so they never see a `gone`. Options: (a) count opt-outs over users with a sent reminder that week, recommended. (b) Add a turn-off button first. Built: (a).
3. Randomization unit. The row asks per user-day. A user sees both arms over a week, so the risk ratio measures the same-day lift, not a weekly habit effect.

## Status

Built 2026-12-16 on `feat/cue-reminders`. Local checks pass: ruff format and check, mypy, the pure draw and copy tests, the worker task tests. DB tests (schema, cues, migrations, privacy) run in CI. No route changes, so the API client stays. Docker stayed off.
