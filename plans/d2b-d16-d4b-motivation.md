# D2b, D16 and D4b: motivation audit copy and the growth line

Design queue rows D2b, D16 and D4b (`plans/design-queue.md`, evidence section #motivation in the "Premove design loop" artifact). Branch `feat/motivation-copy`. Built in that order, smallest first.

## Goal

Copy names the chance, not the failure. The game receipt says "Not yet" and gives the cue as the next step. The This week card adds one line of growth from stored facts.

## D2b Receipt label

- `web/app/game-receipt.tsx`: the outcome label "Missed" becomes "Not yet". "Held" stays.
- Misses still show first. `build_receipt` keeps its rule, so the API does not change. The stored outcome value stays `missed`.
- Under a not-yet moment, one line gives the cue as the next step: "Next game: When they move, ask: what does it attack? If it hits a piece of yours, save that piece before you plan your own move." It reads `FOCUS_CUE` from `web/lib/session/focus.ts`, so the cue has one source. A held moment shows no next step.
- Tests: `web/app/game-receipt.test.tsx` checks both labels, the next step under "Not yet", and no next step under "Held".

## D16 Live copy fixes

- `web/app/session/session-client.tsx`: "This session was missed." becomes "Yesterday's session has closed. Today's is ready."
- `web/app/report/report-cards.tsx`: "free captures missed" becomes "free captures left on the board". "mates missed" becomes "mates left on the board".
- Tests: `web/app/session/session-client.test.tsx` and `web/app/report/report-cards.test.tsx`. No e2e spec uses these strings.

## D4b Growth line on the This week card

- Data: solved items this week. An item counts when its attempt is correct, not skipped, and solved below the move step of the hint ladder (`hints_used < MOVE_STEP`). A solve after the move shows proves nothing. The attempt's local week comes from `attempts.created_at` in the user's timezone, like hops.
- Why solved items, not receipts: receipts read only the newest 5 games and need an import. Solved items exist for every user who trains. Receipts can join the line later, with D9.
- `api/src/premove/sessions/week.py`: `week_rhythm` takes `solved`, the times of each counted solve. `load_week` adds one query on `attempts`. No migration.
- `WeekRhythm.solved`: solves this week. Regenerate the API client.
- `web/app/week-journey.tsx`: "This week: 1 position solved." or "This week: N positions solved." The line hides when the count is 0. "Weeks kept" stays small and stays off the session end screen.
- Tests first: `api/tests/test_session_week.py` pure cases (counts this week only, follows the timezone, no-data week gives 0), the database case adds a solved, a skipped, a step-3 and another user's attempt. `web/app/week-journey.test.tsx`: the line, singular, and hidden at 0.

## Security

`GET /sessions/week` keeps `CurrentUser`. The new query filters by the caller's `user_id`. No new route.

## Motion

No new motion. The growth line is static text.

## Dependencies

None.

## Size

About 40 API code lines, 30 web code lines, 80 test lines, the generated client and docs. One PR.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy api/src` pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_session_week.py -k "not db"` passes. Database tests run in CI.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check` and vitest on the changed test files pass.
- `git diff --exit-code -- packages/api-client` after regeneration.

## Docs

- `docs/reference/glossary.md`: the "Game receipt" row says Held or Not yet.
- `docs/product/design-notes.md`: one dated line.
- `docs/process/session-log.md`: one line.
- `plans/design-queue.md`: the three rows taken, then their results.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D2b, D16 and D4b. D8 lint, D9 and D13 to D15 stay out.
2. Fixed decisions: pass. Next.js, FastAPI, Postgres. Counts come from stored attempts. No LLM text.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. No new route. The week route checks auth and reads only the caller's rows.
6. Tests: pass. Named above. The solve count is tested before the code.
7. Done means: pass. Each check has a command.
8. Size: pass. About 70 code lines.
9. No speculative code: pass. No receipt source for the line yet, no per-theme counts.
10. Plain language: pass. Choices made are listed below.
11. Docs: pass. Listed above.

## Choices made

- The growth line counts solved positions, not receipts. Every training user has them.
- A solve at the move step does not count. It matches the D6 rule that step-3 solves come back later.
- "Yesterday's session has closed. Today's is ready." follows the row. No code sets a session to `missed` today, so this screen does not show yet.
- "Find the move you missed." on the report leak board stays. The row does not list it. D8 lint can flag it.

## Status

Built on `feat/motivation-copy`. Local checks pass: ruff format and check, mypy on the full config, the pure week tests, web typecheck, lint, format and 63 vitest tests in the five changed files. Database tests run in CI. Docker stayed off. No screenshots: no local dev server.
