# D13 Pick today's focus

Design queue row D13 (`plans/design-queue.md`, evidence section #motivation in the "Premove design loop" artifact). Branch `feat/pick-focus`.

## Goal

Today offers two session themes. The coach marks one as its pick, with a one-line reason from the user's games. No reward for either. Each user gets one arm for 14 days: choice or assigned. Both arms are logged. A metric query compares completion and next-week return.

## How themes are picked now

- A session theme is one of the four focus kinds: conversion, better_move, which_blunder, anything_here (`sessions.types.Focus`).
- `compose` takes `PlannerInput.focus`. The focus source fills the own-game slots first. Core puzzles prefer the focus themes (`sessions.themes.puzzle_themes`).
- Today the only focus is the weekly one from the check-in (`user_focus`, 7 days). `load_inputs` reads it with `active_focus`.
- `focus.proposal` ranks the kinds by win chance lost in the newest 20 analyzed games. `focus.templates.evidence_text` writes one factual sentence per kind. No LLM.

## Design

### The offer (pure, `api/src/premove/focus/today.py`)

- `today_offer(moves, games)`: the pick is the top kind of `rank(evidence(moves))`. The reason is `evidence_text` for the pick, so it comes from stored engine facts and tags. The other theme is the next kind by points lost, ignoring the 2-miss floor, ties by round order. No ranked kind gives no offer. The coach never picks without evidence.
- `assign_arm(user_id)`: `choice` or `assigned`, from the first byte of SHA-256 of `d13/<user id>`. Same answer in every process.
- `TRIAL_DAYS = 14`. `in_trial(first_day, day)`: true when the user has no offer yet, or `day` is under 14 days after the first one.

### Arms

- choice: Today shows both themes. The pick carries the "Coach's pick" mark and the reason. The user taps one. Until then the session builds as before.
- assigned: Today shows the pick as today's focus, with the same mark and reason. No button. The pick steers the session at once.
- Neither arm gets a reward. No hop, count or badge differs.
- After 14 days the offer stops for that user. Today goes back to the plain session until the gate picks an arm for everyone.

### When the offer shows

The offer shows only when all hold: setup done, no weekly focus covers today, the user is in the trial window, and a kind has 2 or more misses. A weekly focus is the user's own choice for the week, so a daily pick would contradict it.

### Storage (migration `focus_offers`)

One row per user per local day, written the first time `GET /focus/today` shows an offer. Columns: `id`, `user_id` (cascade), `day`, `arm`, `pick`, `other`, `reason`, `chosen` (null until picked, the pick at once in assigned), `offered_at`, `chosen_at`. Checks: known arm, known kinds, pick differs from other, chosen is pick or other, assigned means chosen is pick, `chosen` and `chosen_at` set together. Unique `(user_id, day)`: two parallel opens insert one row (`ON CONFLICT DO NOTHING`). The same day reads the stored row, so the reason never changes mid-day.

Why a table and not `events`: the planner reads the chosen theme, the stale check needs it indexed, and one row per day needs a unique key.

### Routes (focus module)

- `GET /focus/today`: the day's offer or null. Creates the row on first call. A new assigned row drops the cached session.
- `PUT /focus/today` with `{"focus": kind}`: the choice arm picks pick or other. 404 with no offer today, 409 in the assigned arm or once today's session has started, 422 for a kind not offered. Drops the cached session.
- Both use `CurrentUser`. Both answer 409 before setup.

### Session build

- `load_inputs`: the weekly focus first, else the day's chosen theme (one more query).
- `sessions.today` stale rule: an unstarted row also goes stale when the day's theme was chosen after the build. The existing rebuild path does the rest.

### Web

- `web/lib/focus/today.ts`: `getTodayFocus`, `pickTodayFocus`.
- `web/app/today-focus.tsx`: the "Today's focus" card on the signed-in home, above the session link. Choice arm: two buttons with `aria-pressed`, the pick marked "Coach's pick", the reason under it. Assigned arm: the pick, the mark and the reason. No offer, loading and errors show nothing.
- Motion: none. Static text and buttons, so reduced motion needs nothing.

### Metric query

Goes in `docs/product/growth-retention-and-monetization.md`. Per arm: users, offered days, completion (offered days with a completed daily session) and next-week return (users with a completed session in the 7 days after their 14-day window).

## Tests first

- `api/tests/test_focus_today.py` (pure): pick is the top ranked kind, reason equals the evidence sentence, other is the runner-up below the floor, no ranked kind gives None, arm is stable and both arms occur over 200 ids, trial window edges at day 13 and 14.
- `api/tests/test_schema_focus_offers.py` (DB): one test per check, the unique day, the cascade.
- `api/tests/test_focus_today_routes.py` (DB): sign-in and setup, no offer without evidence or with a weekly focus, choice row has no chosen, assigned row has the pick, same row on a second call, PUT rules (404, 409 assigned, 409 started, 422, 200), the trial ends after 14 days, the chosen theme steers a rebuilt session.
- `api/tests/test_authz.py`, `api/tests/test_no_lichess.py`: both routes.
- `web/app/today-focus.test.tsx`: both arms, the pick mark and reason, pressing a theme, nothing for null.
- `web/lib/focus/today.test.ts`: status mapping.

## Security

Both routes need a signed-in user. Every query filters by the caller's `user_id`. `focus_offers` joins `USER_TABLES`, so deletion and export cover it.

## Dependencies

None.

## Size

Built: about 450 API lines with the migration and docstrings, 140 web lines. Tests extra. Over 400, so two PRs:

1. `feat/pick-focus`: migration, store, routes, session build, regenerated client, docs. Both arms log from the first `GET /focus/today`.
2. `feat/pick-focus-web`, after PR 1 merges: `web/lib/focus/today.ts`, `web/app/today-focus.tsx`, the home page line, their tests and the web rows of `ARCHITECTURE.md`. The commit waits on a local branch of that name.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_focus_today.py` passes. DB tests run in CI.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json` and `npm run generate -w @premove/api-client` give the committed files.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the new test files pass.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the D13 metric query.
- `docs/reference/schema-v1.md`: `focus_offers`.
- `docs/reference/data-deletion.md`: the new user table, if it lists tables.
- `ARCHITECTURE.md`: the focus module row.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D13 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D13. D7, D14 and D15 stay out.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. The reason comes from stored engine facts through a template. No LLM call.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. Two routes, both with `CurrentUser`, both owner-filtered. The table is in the deletion rules.
6. Tests: pass. Named above. Pure tests for the pick, reason and arm come first.
7. Done means: pass. Both arms land in `focus_offers.arm`. The metric query reads them.
8. Size: pass after the split. Two PRs, each near 400 code lines or under.
9. No speculative code: pass. No experiment framework, one arm function for this trial.
10. Plain language: pass. Decisions listed below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. After 14 days, what does the user see? Options: (a) the offer stops, recommended, so next-week return measures what lasts and both arms meet the same baseline. (b) Each user keeps their arm. Built: (a).
2. A weekly focus hides the daily offer. Options: (a) hide, recommended, a daily pick would contradict the user's weekly choice. (b) Offer the weekly focus as one of the two. Built: (a). Users with a weekly focus never enter the trial.
3. The weekly check-in link still shows next to the daily card when no focus is active. Merging the two is a later design row.

## Status

PR 1 built on `feat/pick-focus`. PR 2 waits on the local branch `feat/pick-focus-web`. Local checks pass: ruff format and check, mypy on the API config, the pure today's focus tests, web typecheck, lint, format and vitest on the new files. DB tests (schema, routes, authz, no-Lichess, privacy, migrations) run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.
