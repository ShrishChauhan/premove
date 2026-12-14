# D4 Weekly rhythm

Design queue row D4 (`plans/design-queue.md`, evidence section #week). Branch `feat/weekly-rhythm`.

## Goal

Home shows the Design System v1 weekly knight journey. Each completed session moves the knight one hop. An extra session is one more hop. A missed day costs nothing. After a short week, the new week opens with a fresh-start line. Weeks kept count up. There is no day streak.

## Rules

- A week starts on Monday in the user's timezone. `plans.week_start` uses the same rule.
- A hop is one completed session, by the local date of `completed_at`. Hops count sessions, not days. Two sessions on one day are two hops. D10 card sessions will add hops with no change here.
- A missed day changes nothing. Hops never fall inside a week. Monday puts the knight back on a1 (v1 screen 11).
- A week is kept when its hops reach the user's current `weekly_target`. Weeks kept is a total, never a run. A short week never lowers it.
- The fresh-start line shows when last week was short, the user trained before this week, and this week has no hop yet.
- Weeks use the user's current timezone and current target for every past week. The app stores no target history.

## Design source

`docs/design/claude-design-2026-12-05-states/.../Premove Design System v1.dc.html`, screens 08 (Home, weekly knight journey) and 11 (new week, knight back on a1). The journey is a 3 by 3 board. The knight tours the 8 outer squares in the order a1, b3, c1, a2, c3, b1, a3, c2. Visited squares are purple. The next square has a dim purple edge. The centre square says "2 of 4". Purple marks only the chess element.

## API

- `api/src/premove/sessions/week.py`: `week_rhythm(completed, timezone, now, target)`, a pure function. `load_week(conn, user_id, now)` reads the timezone, the target and every `completed_at` in two queries.
- `WeekRhythm` in `sessions/schemas.py`: `week_start`, `hops`, `target`, `weeks_kept`, `fresh_start`.
- `GET /sessions/week` in `sessions/router.py`. `CurrentUser` checks auth. 409 when setup is missing, like `GET /sessions/today`.
- No migration. No new table. No cache: one small read per home open.

## Web

- `web/lib/session/week.ts`: `RING`, `journey(hops)` (pure: knight square, lit squares, next square, previous square) and `getWeek()`.
- `web/app/week-journey.tsx`: the "This week" card under the focus link on the signed-in home. Renders nothing on error, signed-out or setup. Reserves its height while loading.
- Copy: "Each session moves your knight one hop." Fresh start: "New week, fresh start. Each session moves your knight one hop." Kept: "Week kept. An extra session is one more hop." "Weeks kept: N" shows from 1 on. No loss copy.
- Motion: on mount the knight hops from the previous route square, once, 450 ms. CSS only, inside `prefers-reduced-motion: no-preference`. Reduced motion shows the final frame.

## Guard: sessions under 3 minutes do not rise

A short session is a completed session whose summed `attempts.time_ms` is under 180,000. Nothing new is logged: `attempts.time_ms` already holds each item's time. The metric query goes into `docs/product/growth-retention-and-monetization.md`. Compare the weekly short share for 4 weeks before and after this ships. The guard fails when the share rises by more than its week-to-week range before release. A failed guard means a hop needs a minimum, for example one solved item.

## Tests (first)

- `api/tests/test_session_week.py`, pure: Monday start, Sunday late in a zone east of UTC, a missed day costs nothing, two sessions a day are two hops, weeks kept counts every kept week and never resets, a short week starts fresh, a new user gets no fresh start, a hop hides the fresh-start line, future weeks are ignored.
- Same file, database (CI): 401 signed out, 409 without setup, own completed sessions only.
- `api/tests/test_authz.py`: a case for `GET /sessions/week`.
- `web/lib/session/week.test.ts`: the ring is a knight tour, `journey(0)`, `journey(2)`, wrap at 8.
- `web/app/week-journey.test.tsx`: centre text, each copy line, weeks kept, nothing on failure.

## Dependencies

None.

## Size

About 315 code lines and 285 test lines, plus the generated client and docs. One PR: the code half stays under 400, and an API route with no screen would ship nothing.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy api/src` pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_session_week.py -k "not db"` passes locally. Database tests run in CI. Docker stays off: the desktop app is open.
- `npm run typecheck`, `lint`, `format:check` and `npx vitest run lib/session/week.test.ts app/week-journey.test.tsx` in `web/` pass.
- `git diff --exit-code -- packages/api-client` after regeneration.

## Docs

- `ARCHITECTURE.md`: sessions module row and web session row name `week`.
- `docs/product/growth-retention-and-monetization.md`: the guard query.
- `docs/product/design-notes.md`: one dated line.
- `docs/process/session-log.md`: one line.
- `plans/design-queue.md`: row taken, then the result.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only the D4 row. D5 comeback and D10 card sessions stay out.
2. Fixed decisions: pass. Next.js web, FastAPI, Postgres. CSS motion respects reduced motion.
3. Dependencies: pass. None.
4. License: pass. No GPL code. The journey board is our own div grid, not chessground.
5. Security: pass. The route takes `CurrentUser` and reads only the caller's rows. The authz test covers it. No client database access.
6. Tests: pass. Named above. The week rules are tested before the route.
7. Done means: pass. Each check has a command.
8. Size: pass. About 315 code lines. Tests add 285.
9. No speculative code: pass. No target history, no cache, no new log.
10. Plain language: pass. No decision is open. Choices made are listed below.
11. Docs: pass. Listed above.

## Choices made

- Hops count completed sessions, so a quick session also hops. The guard query watches for rushing instead of a rule up front.
- Weeks kept use today's target for past weeks. A target change rewrites history. This keeps one query and no table.
- The fresh-start line hides after the first hop of the week.

## Status

Built on `feat/weekly-rhythm`. Local checks pass: ruff, mypy, the 13 pure week tests, the route and authz walks, web typecheck, lint, format and 14 vitest tests. Database tests (route, authz, no-Lichess cases) run in CI. Docker stayed off. No screenshots: no local dev server.
