# D3 Find the punishment first

Design queue row D3 (`plans/design-queue.md`, evidence section #predict in the "Premove design loop" artifact). Branch `feat/punish-first`.

## Goal

On own-game items, a wrong move first asks the user for the opponent's best reply. The user plays it on the board. Then the refutation steps as now. Each item gets an arm, predict or show, stable per user and item. Both arms are logged. The Phase I gate reads a re-test 3 or more days later.

## What exists

- An own-game item plays in mode `own` (`web/lib/session/player.ts`). A wrong move ends in phase `refutation` with the position after the move and the engine line.
- `web/app/session/refutation.tsx` shows "Why not my move". A read-only board steps the line one ply per tap. "Try again" goes back to the item.
- Nothing asks for the reply first. Nothing logs an arm.
- `events` holds product analytics rows (`user_id`, `name`, `props`). No code writes it yet. Deletion and export already cover it.
- The planner draws own-game items from the user's moves each session with no exclusion of past attempts. So the same item comes back in a later session. That is the re-test.

## Rules

- The punishment is the first move of the engine line after the user's wrong move: `pv[0]`.
- Arm: `predict` or `show`, from the first byte of SHA-256 of `d3/<user id>/<item id>`. Even means predict. Same answer in every process and on every re-test of that item.
- Every own-game item (`source = user_game`) gets an arm. Puzzles get none. Guest items get none, so guests see the refutation as now.
- Predict arm: on each wrong move, the refutation opens with "Find the punishment" and "Play your opponent's best reply." The board takes one move for the side to move. A "Show it" button gives up.
- One try. A match with `pv[0]` reads "You found it." Any other move, or "Show it", reads "The punishment: Nxe5." Either way the first ply of the line shows, and the stepper goes on as now.
- Exact match only. A second reply as good as `pv[0]` reads as missed. The gate reads re-test accuracy, not this count, so the arms stay fair.
- An empty line skips the ask. "Try again" and the line stay hidden while the ask is open. Skip stays open.
- Show arm: the refutation as now.
- No motion is added. The board change is a static redraw, so reduced motion needs nothing.

## Logging

- `AttemptBody` gains `refutations` (refutations shown, 0 to 50) and `punishments_found` (replies found, never above `refutations`). Both default to 0, so older clients still save.
- `save_attempt`: a new attempt on an own-game item writes one `events` row, name `punish_first`. Props: `session_id`, `item_id`, `arm`, `refutations`, `found`. The server computes the arm. The show arm stores `found` 0. No personal data in props.
- `GET /sessions/today` fills `TodayItem.punish_arm` on the way out, for cached and fresh answers. A cache entry from before the release still gets the arm.
- No migration, no new route.

## API

- `api/src/premove/sessions/punish.py`, pure: `Arm`, `punish_arm(user_id, item_id)`, `with_arms(session, user_id)`, `punish_props(...)`.
- `schemas.py`: `TodayItem.punish_arm: Arm | None = None`. `AttemptBody.refutations`, `AttemptBody.punishments_found`, a check that found is not above refutations.
- `progress.py`: read the item once for a new attempt. Log the event for own-game items. Unlock cards as now.
- `router.py`: `get_today` returns `with_arms(entry, user.user_id)`.
- OpenAPI changes, so regenerate `packages/api-client`.

## Web

- `web/lib/session/player.ts`: the `refutation` phase gains `ask` (waiting for the reply) and `found`. `PlayerState` gains `refutations` and `punishmentsFound`. New action `punish` with an optional move. `retry` waits while the ask is open. `attemptResult` returns both counts.
- `web/app/session/refutation.tsx`: props `ask` and `onPunish`. Ask view: heading "Find the punishment", the line, an active board, "Show it". Any answer shows the first ply, then the stepper.
- `web/app/session/item-player.tsx`: passes the new props and the two counts in the body. Its status region, which stays mounted for screen readers, says "You found it." or "The punishment: X.".
- `web/app/lab/session`: no change. Fixtures have no arm, so they play the show arm.

## Tests first

- `api/tests/test_session_punish.py` (pure): the arm is stable for one user and item, differs across items, both arms occur over 200 items near half each, `with_arms` sets own-game items only, props for the show arm store found 0.
- `api/tests/test_session_progress.py` (DB, CI): a new own-game attempt writes one event with the computed arm, a repeat writes none, a puzzle attempt writes none, the body check rejects found above refutations.
- `api/tests/test_sessions_today.py` (DB, CI): the route sets `punish_arm` on own-game items and none on puzzles.
- `web/lib/session/player.test.ts`: predict arm asks after a wrong move, a matching move counts as found, a wrong move or "Show it" does not, retry waits for the answer, the show arm never asks, an empty line never asks, the attempt result carries both counts.
- `web/app/session/refutation.test.tsx`: the ask view, a played reply, "Show it", the first ply after the answer.
- `web/app/session/item-player.test.tsx`: both arms end to end, the result line, the body carries `refutations` and `punishments_found`.
- Fixtures that build an `AttemptBody` add the two counts: the generated type requires defaulted fields. `web/e2e/session.spec.ts` expects 0 and 0.

## Metric query

Goes in `docs/product/growth-retention-and-monetization.md`. First exposure per user and item: the first `punish_first` event with `refutations > 0`. Re-test: the next unskipped attempt on that item 3 or more days later. Per arm: users, re-tests, correct share. The gate: predict at least 5 points above show, else remove the ask. Guard: completed session time stays under 11 minutes.

## Security

No new route. `GET /sessions/today` and the attempts route keep `CurrentUser`. The event row carries the caller's `user_id` only. The arm needs no secret: knowing it changes nothing for the user.

## Dependencies

None.

## Size

About 60 API code lines and 120 web code lines, plus the regenerated client, about 300 test lines and docs. One PR.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_session_punish.py` passes. DB tests run in CI. Docker stays off.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json` and `npm run generate -w @premove/api-client` give the committed files.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, `npx vitest run lib/session app/session` pass.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the D3 metric query and gate.
- `docs/reference/glossary.md`: a "Punishment" row.
- `ARCHITECTURE.md`: the sessions row names `punish` and the event.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D3 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D3. D1 coach claims and D11 ghost stay out.
2. Fixed decisions: pass. The engine line is the answer. No LLM. FastAPI, Postgres, Next.js.
3. Dependencies: pass. None.
4. License: pass. Our own board and stepper.
5. Security: pass. No new route. Both touched routes keep `CurrentUser`. The event is owner-scoped and covered by deletion and export.
6. Tests: pass. Named above. Arm and flow tests come first.
7. Done means: pass. Every own-game attempt logs its arm in `events`. The metric query reads both arms.
8. Size: pass. About 180 code lines.
9. No speculative code: pass. One arm function for this trial. No experiment framework.
10. Plain language: pass. Choices and decisions listed below.
11. Docs: pass. Listed above.

## Choices made

- The ask attaches to the existing refutation, which shows on a wrong move. The item never shows the game move today, so "the user's mistake" is the wrong move in the item.
- `events`, not a migration. Nothing in the app reads the arm back. The metric query joins `events` to `attempts`.
- The server computes and logs the arm. The client only receives it.
- One try at the reply. More tries would stretch session time, which the gate guards.

## Decisions for Shrish

1. Which mistake gets the ask? Options: (a) the wrong move in the item, built, it reuses the refutation and costs no extra step on a solve. (b) The game move that made the item: show it first and ask for its punishment before the item. Needs the game move in the API and adds a step to every own-game item. Recommendation: (a), revisit if the gate passes.
2. A reply as good as the engine's reads as missed. Options: (a) exact match, built. (b) A second search judges the reply. Recommendation: (a), the found count is not the gate.

## Status

Built 2026-12-16 on `feat/punish-first`. Local checks pass: ruff format and check, mypy on the API config, the pure punish tests, web typecheck, lint, format and vitest on `lib/session` and `app/session`. DB tests (progress, today) and e2e run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.
